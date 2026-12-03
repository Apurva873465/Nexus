"""Document conversion (Phase 9).

Converts between formats within a family:

* documents  — pdf / docx / txt / md (via extracted text + structure);
* spreadsheets — xlsx / csv.

Cross-family conversions (e.g. docx -> xlsx) are rejected with a clear error,
since there is no meaningful mapping between them.
"""

from __future__ import annotations

from pathlib import Path

from .errors import DocumentConversionError, UnsupportedDocumentError
from .formats import format_from_path, kind_for
from .readers import read_document
from .schemas import ConversionResult, DocumentContent, DocumentFormat, DocumentKind, SheetData, SpreadsheetContent
from .writers import write_csv, write_docx, write_pdf, write_text, write_xlsx


def convert_document(
    source: Path | str,
    output: Path | str,
    *,
    target_format: DocumentFormat | None = None,
) -> ConversionResult:
    """Convert *source* into *output* (or *target_format*)."""
    src = Path(source)
    out = Path(output)
    if not src.exists():
        raise DocumentConversionError(f"Source document not found: {src}")

    source_fmt = format_from_path(src)
    target_fmt = target_format or format_from_path(out)
    if kind_for(source_fmt) is not kind_for(target_fmt):  # cross-family
        raise DocumentConversionError(
            f"Cannot convert a {kind_for(source_fmt).value} ({source_fmt.value}) "
            f"into a {kind_for(target_fmt).value} ({target_fmt.value})."
        )

    out.parent.mkdir(parents=True, exist_ok=True)
    if kind_for(source_fmt) is DocumentKind.SPREADSHEET:
        _convert_spreadsheet(src, out, target_fmt)
    else:
        _convert_document(src, out, target_fmt)

    return ConversionResult(
        source=str(src),
        output=str(out),
        source_format=source_fmt,
        target_format=target_fmt,
        size_bytes=out.stat().st_size,
    )


def _convert_document(src: Path, out: Path, target: DocumentFormat) -> None:
    extract = read_document(src)
    content = DocumentContent(title=extract.title, blocks=extract.blocks)
    if target is DocumentFormat.DOCX:
        write_docx(out, content)
    elif target is DocumentFormat.PDF:
        write_pdf(out, content)
    elif target is DocumentFormat.MD:
        write_text(out, content, as_markdown=True)
    elif target is DocumentFormat.TXT:
        write_text(out, content, as_markdown=False)
    else:
        raise UnsupportedDocumentError(f"Cannot write documents as {target.value}.")


def _convert_spreadsheet(src: Path, out: Path, target: DocumentFormat) -> None:
    extract = read_document(src)
    sheets = extract.sheets or [SheetData(rows=[])]
    if target is DocumentFormat.XLSX:
        write_xlsx(out, SpreadsheetContent(title=extract.title, sheets=sheets))
    elif target is DocumentFormat.CSV:
        write_csv(out, sheets[0])
    else:
        raise UnsupportedDocumentError(f"Cannot write spreadsheets as {target.value}.")
