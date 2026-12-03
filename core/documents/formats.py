"""Format helpers for the document studio (Phase 9).

Maps filenames to :class:`DocumentFormat`, groups formats by
:class:`DocumentKind`, and reports which optional libraries back each format.
Dependency-free apart from the schemas module so the tools layer can use it
cheaply.
"""

from __future__ import annotations

import importlib
from pathlib import Path

from .errors import UnsupportedDocumentError
from .schemas import DocumentFormat, DocumentKind

_EXTENSION_MAP: dict[str, DocumentFormat] = {
    ".pdf": DocumentFormat.PDF,
    ".docx": DocumentFormat.DOCX,
    ".xlsx": DocumentFormat.XLSX,
    ".xlsm": DocumentFormat.XLSX,
    ".pptx": DocumentFormat.PPTX,
    ".csv": DocumentFormat.CSV,
    ".txt": DocumentFormat.TXT,
    ".text": DocumentFormat.TXT,
    ".md": DocumentFormat.MD,
    ".markdown": DocumentFormat.MD,
}

_KIND_MAP: dict[DocumentFormat, DocumentKind] = {
    DocumentFormat.PDF: DocumentKind.DOCUMENT,
    DocumentFormat.DOCX: DocumentKind.DOCUMENT,
    DocumentFormat.TXT: DocumentKind.DOCUMENT,
    DocumentFormat.MD: DocumentKind.DOCUMENT,
    DocumentFormat.XLSX: DocumentKind.SPREADSHEET,
    DocumentFormat.CSV: DocumentKind.SPREADSHEET,
    DocumentFormat.PPTX: DocumentKind.PRESENTATION,
}

# Which importable module backs reading/writing each format.
_FORMAT_LIBRARY: dict[DocumentFormat, str] = {
    DocumentFormat.PDF: "pypdf",       # read (write is reportlab)
    DocumentFormat.DOCX: "docx",       # python-docx
    DocumentFormat.XLSX: "openpyxl",
    DocumentFormat.PPTX: "pptx",       # python-pptx
    DocumentFormat.CSV: "",            # standard library
    DocumentFormat.TXT: "",            # standard library
    DocumentFormat.MD: "",             # standard library
}

_PDF_WRITER_LIBRARY = "reportlab"


def format_from_path(path: str | Path) -> DocumentFormat:
    """Return the :class:`DocumentFormat` implied by *path*'s extension."""
    suffix = Path(str(path)).suffix.lower()
    fmt = _EXTENSION_MAP.get(suffix)
    if fmt is None:
        allowed = ", ".join(sorted(e.lstrip(".") for e in _EXTENSION_MAP))
        raise UnsupportedDocumentError(
            f"Unknown document extension '{suffix or path}'. Supported: {allowed}"
        )
    return fmt


def kind_for(fmt: DocumentFormat) -> DocumentKind:
    """Return the :class:`DocumentKind` a format belongs to."""
    return _KIND_MAP[fmt]


def is_document(fmt: DocumentFormat) -> bool:
    return kind_for(fmt) is DocumentKind.DOCUMENT


def is_spreadsheet(fmt: DocumentFormat) -> bool:
    return kind_for(fmt) is DocumentKind.SPREADSHEET


def is_presentation(fmt: DocumentFormat) -> bool:
    return kind_for(fmt) is DocumentKind.PRESENTATION


def format_names() -> list[str]:
    return [f.value for f in DocumentFormat]


def library_available(module: str) -> bool:
    """True if *module* can be imported (missing optional libs are tolerated)."""
    if not module:
        return True
    try:
        importlib.import_module(module)
    except Exception:  # noqa: BLE001 - any import failure means "unavailable"
        return False
    return True


def format_availability() -> dict[str, dict[str, object]]:
    """Report, per format, whether the backing library is available."""
    report: dict[str, dict[str, object]] = {}
    for fmt in DocumentFormat:
        lib = _FORMAT_LIBRARY[fmt]
        writable = True
        write_lib = lib
        if fmt is DocumentFormat.PDF:
            write_lib = _PDF_WRITER_LIBRARY
        if write_lib:
            writable = library_available(write_lib)
        report[fmt.value] = {
            "kind": kind_for(fmt).value,
            "read_library": lib or "stdlib",
            "write_library": write_lib or "stdlib",
            "available": library_available(lib) if lib else True,
            "writable": writable,
        }
    return report


def supported_extension(fmt: DocumentFormat) -> str:
    """The canonical extension (with dot) for a format."""
    return f".{fmt.value}"
