"""Document readers for the document studio (Phase 9).

:func:`read_document` extracts text + structure from any supported format and
:func:`inspect_document` returns lightweight metadata. Both are read-only.

Libraries are imported lazily so a missing dependency raises a clear
:class:`DocumentLibraryError`.
"""

from __future__ import annotations

import csv as _csv
from pathlib import Path

from .errors import (
    DocumentLibraryError,
    DocumentNotFoundError,
    DocumentReadError,
    UnsupportedDocumentError,
)
from .formats import format_from_path, kind_for
from .markdown import parse_markdown
from .schemas import (
    Block,
    BlockKind,
    DocumentExtract,
    DocumentFormat,
    DocumentInfo,
    DocumentKind,
    SheetData,
    SlideData,
)


def _require(module: str, package: str) -> object:
    try:
        return __import__(module)
    except Exception as exc:  # noqa: BLE001
        raise DocumentLibraryError(
            f"'{package}' is required to read this format but is not installed. "
            f"Install it with: pip install {package}"
        ) from exc


def _check_exists(path: Path) -> None:
    if not path.exists():
        raise DocumentNotFoundError(f"Document not found: {path}")
    if not path.is_file():
        raise DocumentReadError(f"Not a file: {path}")


def _paragraph_blocks(text: str) -> list[Block]:
    blocks: list[Block] = []
    for chunk in text.replace("\r\n", "\n").replace("\r", "\n").split("\n\n"):
        cleaned = " ".join(line.strip() for line in chunk.splitlines() if line.strip())
        if cleaned:
            blocks.append(Block(kind=BlockKind.PARAGRAPH, text=cleaned))
    return blocks


def _count_words(text: str) -> int:
    return len([w for w in text.split() if w])


# --------------------------------------------------------------------------
# inspection
# --------------------------------------------------------------------------
def inspect_document(path: Path | str) -> DocumentInfo:
    """Return metadata for the document at *path*."""
    target = Path(path)
    _check_exists(target)
    fmt = format_from_path(target)
    kind = kind_for(fmt)
    size = target.stat().st_size
    info = DocumentInfo(path=str(target), format=fmt, kind=kind, size_bytes=size)

    if fmt is DocumentFormat.DOCX:
        docx = _require("docx", "python-docx")
        try:
            document = docx.Document(str(target))
        except Exception as exc:  # noqa: BLE001
            raise DocumentReadError(f"Could not read DOCX '{target}': {exc}") from exc
        paragraphs = [p.text for p in document.paragraphs]
        text = "\n".join(paragraphs)
        info.paragraphs = len(paragraphs)
        info.words = _count_words(text)
        info.characters = len(text)
        info.title = document.core_properties.title or _first_heading(document) or target.stem
    elif fmt is DocumentFormat.PDF:
        pypdf = _require("pypdf", "pypdf")
        try:
            reader = pypdf.PdfReader(str(target))
            pages = len(reader.pages)
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception as exc:  # noqa: BLE001
            raise DocumentReadError(f"Could not read PDF '{target}': {exc}") from exc
        info.pages = pages
        info.words = _count_words(text)
        info.characters = len(text)
        info.title = target.stem
    elif fmt in (DocumentFormat.TXT, DocumentFormat.MD):
        text = _read_text(target)
        info.words = _count_words(text)
        info.characters = len(text)
        info.title = _markdown_title(text) if fmt is DocumentFormat.MD else target.stem
    elif fmt is DocumentFormat.XLSX:
        openpyxl = _require("openpyxl", "openpyxl")
        try:
            workbook = openpyxl.load_workbook(str(target), read_only=True, data_only=True)
        except Exception as exc:  # noqa: BLE001
            raise DocumentReadError(f"Could not read XLSX '{target}': {exc}") from exc
        info.sheets = len(workbook.sheetnames)
        info.title = target.stem
    elif fmt is DocumentFormat.CSV:
        rows = list(_csv.reader(_open_text(target)))
        info.sheets = 1
        info.paragraphs = len(rows)
        info.title = target.stem
    elif fmt is DocumentFormat.PPTX:
        pptx = _require("pptx", "python-pptx")
        try:
            prs = pptx.Presentation(str(target))
        except Exception as exc:  # noqa: BLE001
            raise DocumentReadError(f"Could not read PPTX '{target}': {exc}") from exc
        info.slides = len(prs.slides)
        info.title = prs.core_properties.title or target.stem
    else:  # pragma: no cover - all formats handled above
        raise UnsupportedDocumentError(f"Unsupported format: {fmt}")
    return info


# --------------------------------------------------------------------------
# extraction
# --------------------------------------------------------------------------
def read_document(path: Path | str) -> DocumentExtract:
    """Extract text + structure from the document at *path*."""
    target = Path(path)
    _check_exists(target)
    fmt = format_from_path(target)
    kind = kind_for(fmt)
    extract = DocumentExtract(path=str(target), format=fmt, kind=kind)

    if fmt is DocumentFormat.DOCX:
        docx = _require("docx", "python-docx")
        try:
            document = docx.Document(str(target))
        except Exception as exc:  # noqa: BLE001
            raise DocumentReadError(f"Could not read DOCX '{target}': {exc}") from exc
        extract.blocks = _docx_blocks(document)
        extract.title = document.core_properties.title or _first_heading(document) or target.stem
        extract.text = "\n".join(
            block.text or " ".join(" ".join(row) for row in block.rows) for block in extract.blocks
        )
    elif fmt is DocumentFormat.PDF:
        pypdf = _require("pypdf", "pypdf")
        try:
            reader = pypdf.PdfReader(str(target))
        except Exception as exc:  # noqa: BLE001
            raise DocumentReadError(f"Could not read PDF '{target}': {exc}") from exc
        page_texts = [(page.extract_text() or "") for page in reader.pages]
        extract.text = "\n\n".join(page_texts)
        extract.blocks = _paragraph_blocks(extract.text)
        extract.title = target.stem
        extract.metadata = {"pages": len(reader.pages)}
    elif fmt is DocumentFormat.MD:
        text = _read_text(target)
        extract.text = text
        extract.blocks = parse_markdown(text)
        extract.title = _markdown_title(text) or target.stem
    elif fmt is DocumentFormat.TXT:
        text = _read_text(target)
        extract.text = text
        extract.blocks = _paragraph_blocks(text)
        first_line = text.strip().splitlines()[0] if text.strip() else target.stem
        extract.title = first_line
    elif fmt is DocumentFormat.XLSX:
        extract.sheets, extract.text, extract.title = _read_xlsx(target)
    elif fmt is DocumentFormat.CSV:
        rows = [[str(cell) for cell in row] for row in _csv.reader(_open_text(target))]
        sheet = SheetData(name=target.stem, rows=rows)
        extract.sheets = [sheet]
        extract.text = "\n".join("  ".join(row) for row in rows)
        extract.title = target.stem
    elif fmt is DocumentFormat.PPTX:
        extract.slides, extract.text, extract.title = _read_pptx(target)
    else:  # pragma: no cover
        raise UnsupportedDocumentError(f"Unsupported format: {fmt}")
    return extract


# --------------------------------------------------------------------------
# per-format helpers
# --------------------------------------------------------------------------
def _read_text(path: Path) -> str:
    for encoding in ("utf-8", "utf-8-sig", "cp1252", "latin-1"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="replace")


def _open_text(path: Path):
    return path.open("r", encoding="utf-8", errors="replace", newline="")


def _markdown_title(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip()
    return ""


def _first_heading(document) -> str:
    for paragraph in document.paragraphs:
        style = getattr(paragraph.style, "name", "") or ""
        if style.startswith("Heading") and paragraph.text.strip():
            return paragraph.text.strip()
    return ""


def _docx_blocks(document) -> list[Block]:
    blocks: list[Block] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        style = getattr(paragraph.style, "name", "") or ""
        if not text:
            continue
        if style.startswith("Heading"):
            level = 1
            digits = [ch for ch in style if ch.isdigit()]
            if digits:
                level = int("".join(digits))
            blocks.append(Block(kind=BlockKind.HEADING, text=text, level=max(1, min(6, level))))
        elif style == "List Bullet":
            blocks.append(Block(kind=BlockKind.BULLET, text=text))
        elif style == "List Number":
            blocks.append(Block(kind=BlockKind.NUMBER, text=text))
        elif style == "Quote":
            blocks.append(Block(kind=BlockKind.QUOTE, text=text))
        else:
            blocks.append(Block(kind=BlockKind.PARAGRAPH, text=text))
    for table in document.tables:
        rows = [[cell.text.strip() for cell in row.cells] for row in table.rows]
        if rows:
            blocks.append(Block(kind=BlockKind.TABLE, rows=rows))
    return blocks


def _read_xlsx(path: Path) -> tuple[list[SheetData], str, str]:
    openpyxl = _require("openpyxl", "openpyxl")
    try:
        workbook = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise DocumentReadError(f"Could not read XLSX '{path}': {exc}") from exc
    sheets: list[SheetData] = []
    text_lines: list[str] = []
    for name in workbook.sheetnames:
        worksheet = workbook[name]
        rows = [[cell for cell in row] for row in worksheet.iter_rows(values_only=True)]
        sheets.append(SheetData(name=name, rows=rows))
        for row in rows:
            text_lines.append("  ".join("" if cell is None else str(cell) for cell in row))
    return sheets, "\n".join(text_lines), path.stem


def _read_pptx(path: Path) -> tuple[list[SlideData], str, str]:
    pptx = _require("pptx", "python-pptx")
    try:
        prs = pptx.Presentation(str(path))
    except Exception as exc:  # noqa: BLE001
        raise DocumentReadError(f"Could not read PPTX '{path}': {exc}") from exc
    slides: list[SlideData] = []
    text_lines: list[str] = []
    for slide in prs.slides:
        title = ""
        bullets: list[str] = []
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            if shape == slide.shapes.title:
                title = shape.text_frame.text.strip()
                continue
            for paragraph in shape.text_frame.paragraphs:
                value = paragraph.text.strip()
                if value:
                    bullets.append(value)
        notes = ""
        if slide.has_notes_slide:
            notes = slide.notes_slide.notes_text_frame.text.strip()
        slides.append(SlideData(title=title, bullets=bullets, notes=notes))
        text_lines.append(title)
        text_lines.extend(f"- {b}" for b in bullets)
    title = prs.core_properties.title or (slides[0].title if slides else path.stem)
    return slides, "\n".join(text_lines), title
