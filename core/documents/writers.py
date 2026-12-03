"""Document writers for the document studio (Phase 9).

Each ``write_*`` function turns a content model into a real file:

* ``write_docx``  - python-docx (Word)
* ``write_pdf``   - ReportLab (Platypus flowables)
* ``write_text``  - plain text / Markdown (standard library)
* ``write_xlsx``  - openpyxl (Excel)
* ``write_csv``   - standard library ``csv``
* ``write_pptx``  - python-pptx (PowerPoint)

Libraries are imported lazily so a missing optional dependency surfaces as a
:class:`DocumentLibraryError` with an actionable message instead of an import
error at module load.
"""

from __future__ import annotations

import csv as _csv
from pathlib import Path

from .errors import DocumentLibraryError, DocumentWriteError
from .markdown import blocks_to_markdown
from .schemas import Block, BlockKind, DocumentContent, PresentationContent, SheetData, SpreadsheetContent


def _require(module: str, package: str) -> object:
    try:
        return __import__(module)
    except Exception as exc:  # noqa: BLE001 - wrap any import failure
        raise DocumentLibraryError(
            f"'{package}' is required for this format but is not installed. "
            f"Install it with: pip install {package}"
        ) from exc


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------
# rich documents
# --------------------------------------------------------------------------
def write_docx(path: Path, content: DocumentContent) -> None:
    """Write a Word ``.docx`` from structured :class:`DocumentContent`."""
    docx = _require("docx", "python-docx")
    try:
        document = docx.Document()
        if content.title:
            document.add_heading(content.title, level=0)
        if content.subtitle:
            document.add_paragraph(content.subtitle, style="Subtitle")
        for block in content.blocks:
            _docx_block(document, block)
        if content.author:
            document.core_properties.author = content.author
        _ensure_parent(path)
        document.save(str(path))
    except DocumentLibraryError:
        raise
    except Exception as exc:  # noqa: BLE001 - normalise writer failures
        raise DocumentWriteError(f"Could not write DOCX '{path}': {exc}") from exc


def _docx_block(document, block: Block) -> None:
    if block.kind is BlockKind.HEADING:
        document.add_heading(block.text, level=max(1, min(9, block.level or 1)))
    elif block.kind is BlockKind.BULLET:
        document.add_paragraph(block.text, style="List Bullet")
    elif block.kind is BlockKind.NUMBER:
        document.add_paragraph(block.text, style="List Number")
    elif block.kind is BlockKind.QUOTE:
        document.add_paragraph(block.text, style="Quote")
    elif block.kind is BlockKind.CODE:
        paragraph = document.add_paragraph(block.text)
        run = paragraph.runs[0] if paragraph.runs else paragraph.add_run(block.text)
        run.font.name = "Consolas"
    elif block.kind is BlockKind.TABLE:
        _docx_table(document, block.rows)
    else:
        document.add_paragraph(block.text)


def _docx_table(document, rows: list[list[str]]) -> None:
    if not rows:
        return
    columns = max(len(row) for row in rows)
    table = document.add_table(rows=len(rows), cols=columns)
    table.style = "Light Grid Accent 1"
    for r, row in enumerate(rows):
        for c in range(columns):
            table.cell(r, c).text = row[c] if c < len(row) else ""


def write_pdf(path: Path, content: DocumentContent) -> None:
    """Write a PDF from structured :class:`DocumentContent` (ReportLab)."""
    _require("reportlab", "reportlab")
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import (
        ListFlowable,
        ListItem,
        PageBreak,
        Paragraph,
        Preformatted,
        SimpleDocTemplate,
        Spacer,
        Table,
        TableStyle,
    )

    styles = getSampleStyleSheet()
    flowables: list = []
    if content.title:
        flowables.append(Paragraph(content.title, styles["Title"]))
    if content.subtitle:
        flowables.append(Paragraph(content.subtitle, styles["Italic"]))
    if content.title or content.subtitle:
        flowables.append(Spacer(1, 12))

    pending_list: list = []

    def flush_list() -> None:
        if pending_list:
            flowables.append(ListFlowable(pending_list, bulletType="bullet", leftIndent=18))
            pending_list.clear()

    try:
        for block in content.blocks:
            if block.kind in (BlockKind.BULLET, BlockKind.NUMBER):
                pending_list.append(ListItem(Paragraph(block.text or " ")))
                continue
            flush_list()
            if block.kind is BlockKind.HEADING:
                level = max(1, min(4, block.level or 1))
                flowables.append(Paragraph(block.text, styles[f"Heading{level}"]))
            elif block.kind is BlockKind.QUOTE:
                flowables.append(Paragraph(block.text, styles["Italic"]))
            elif block.kind is BlockKind.CODE:
                flowables.append(Preformatted(block.text, styles["Code"]))
            elif block.kind is BlockKind.TABLE:
                flowables.append(_pdf_table(block.rows, Table, TableStyle, styles, colors))
            else:
                flowables.append(Paragraph(block.text or " ", styles["BodyText"]))
        flush_list()
        _ensure_parent(path)
        SimpleDocTemplate(str(path), pagesize=A4, title=content.title or None).build(flowables)
    except DocumentLibraryError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise DocumentWriteError(f"Could not write PDF '{path}': {exc}") from exc


def _pdf_table(rows: list[list[str]], table_cls, style_cls, styles, colors):
    if not rows:
        return Preformatted("", styles["Code"])
    columns = max(len(row) for row in rows)
    data = [[(row[c] if c < len(row) else "") for c in range(columns)] for row in rows]
    table = table_cls(data, hAlign="LEFT")
    table.setStyle(
        style_cls(
            [
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("BACKGROUND", (0, 0), (-1, 0), colors.whitesmoke),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
            ]
        )
    )
    return table


def write_text(path: Path, content: DocumentContent, *, as_markdown: bool = True) -> None:
    """Write plain text or Markdown from structured content."""
    try:
        _ensure_parent(path)
        if as_markdown:
            path.write_text(blocks_to_markdown(content.title, content.blocks), encoding="utf-8")
        else:
            lines: list[str] = []
            if content.title:
                lines.append(content.title)
                lines.append("=" * len(content.title))
            for block in content.blocks:
                if block.kind is BlockKind.TABLE:
                    lines.extend("  ".join(row) for row in block.rows)
                else:
                    lines.append(block.text)
            path.write_text("\n".join(lines).strip() + "\n", encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        raise DocumentWriteError(f"Could not write text '{path}': {exc}") from exc


# --------------------------------------------------------------------------
# spreadsheets
# --------------------------------------------------------------------------
def write_xlsx(path: Path, content: SpreadsheetContent) -> None:
    """Write an Excel ``.xlsx`` workbook (openpyxl)."""
    openpyxl = _require("openpyxl", "openpyxl")
    try:
        workbook = openpyxl.Workbook()
        sheets = content.sheets or [SheetData()]
        for index, sheet in enumerate(sheets):
            worksheet = workbook.active if index == 0 else workbook.create_sheet()
            worksheet.title = _safe_sheet_title(sheet.name or f"Sheet{index + 1}")
            for row in sheet.rows:
                worksheet.append(list(row))
            if sheet.header and sheet.rows:
                for cell in worksheet[1]:
                    cell.font = openpyxl.styles.Font(bold=True)
        _ensure_parent(path)
        workbook.save(str(path))
    except DocumentLibraryError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise DocumentWriteError(f"Could not write XLSX '{path}': {exc}") from exc


def write_csv(path: Path, sheet: SheetData) -> None:
    """Write a single worksheet as CSV (standard library)."""
    try:
        _ensure_parent(path)
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = _csv.writer(handle)
            for row in sheet.rows:
                writer.writerow(["" if cell is None else cell for cell in row])
    except Exception as exc:  # noqa: BLE001
        raise DocumentWriteError(f"Could not write CSV '{path}': {exc}") from exc


def _safe_sheet_title(title: str) -> str:
    cleaned = "".join(ch for ch in str(title) if ch not in "[]:*?/\\").strip()
    return (cleaned or "Sheet")[:31]


# --------------------------------------------------------------------------
# presentations
# --------------------------------------------------------------------------
def write_pptx(path: Path, content: PresentationContent) -> None:
    """Write a PowerPoint ``.pptx`` deck (python-pptx)."""
    pptx = _require("pptx", "python-pptx")
    try:
        prs = pptx.Presentation()
        # title slide
        title_layout = prs.slide_layouts[0]
        title_slide = prs.slides.add_slide(title_layout)
        title_slide.shapes.title.text = content.title or "Presentation"
        if content.subtitle and len(title_slide.placeholders) > 1:
            title_slide.placeholders[1].text = content.subtitle
        for slide in content.slides:
            _pptx_slide(prs, slide)
        if content.author:
            prs.core_properties.author = content.author
        _ensure_parent(path)
        prs.save(str(path))
    except DocumentLibraryError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise DocumentWriteError(f"Could not write PPTX '{path}': {exc}") from exc


def _pptx_slide(prs, slide) -> None:
    # Layout 1: title + content body.
    layout = prs.slide_layouts[1]
    new_slide = prs.slides.add_slide(layout)
    new_slide.shapes.title.text = slide.title or ""
    body = None
    for placeholder in new_slide.placeholders:
        if placeholder.placeholder_format.idx == 1:
            body = placeholder
            break
    if body is not None:
        items = list(slide.bullets) or ([slide.subtitle] if slide.subtitle else [])
        if items:
            body.text = items[0]
            for extra in items[1:]:
                paragraph = body.text_frame.add_paragraph()
                paragraph.text = extra
                paragraph.level = 0
    if slide.notes and new_slide.has_notes_slide:
        new_slide.notes_slide.notes_text_frame.text = slide.notes
