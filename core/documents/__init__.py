"""Document & productivity studio (Phase 9).

Generates and reads professional files — PDF, DOCX, XLSX, PPTX, CSV, TXT and
Markdown — through a single :class:`DocumentStudio` façade. Everything is local
(python-docx, openpyxl, python-pptx, ReportLab, pypdf) and every produced file
is verified before the studio reports success.
"""

from __future__ import annotations

from .convert import convert_document
from .engine import DocumentEngine
from .errors import (
    DocumentConversionError,
    DocumentError,
    DocumentLibraryError,
    DocumentNotFoundError,
    DocumentReadError,
    DocumentVerificationError,
    DocumentWriteError,
    UnsupportedDocumentError,
)
from .formats import (
    format_availability,
    format_from_path,
    format_names,
    kind_for,
)
from .markdown import blocks_to_html, blocks_to_markdown, markdown_to_text, parse_markdown
from .preview import preview_document
from .readers import inspect_document, read_document
from .schemas import (
    Block,
    BlockKind,
    ConversionResult,
    DocumentContent,
    DocumentExtract,
    DocumentFormat,
    DocumentInfo,
    DocumentKind,
    PresentationContent,
    SheetData,
    SlideData,
    SpreadsheetContent,
    SummaryResult,
    VerificationResult,
)
from .studio import DocumentStudio
from .summarize import summarize_document, summarize_text
from .templates import (
    DocumentTemplate,
    document_from_template,
    get_template,
    list_templates,
    presentation_from_template,
    spreadsheet_from_template,
    template_names,
)
from .verify import ensure_verified, verify_document

__all__ = [
    # studio / engine
    "DocumentStudio",
    "DocumentEngine",
    # schemas
    "Block",
    "BlockKind",
    "ConversionResult",
    "DocumentContent",
    "DocumentExtract",
    "DocumentFormat",
    "DocumentInfo",
    "DocumentKind",
    "PresentationContent",
    "SheetData",
    "SlideData",
    "SpreadsheetContent",
    "SummaryResult",
    "VerificationResult",
    # errors
    "DocumentError",
    "DocumentNotFoundError",
    "UnsupportedDocumentError",
    "DocumentReadError",
    "DocumentWriteError",
    "DocumentConversionError",
    "DocumentVerificationError",
    "DocumentLibraryError",
    # functions
    "format_from_path",
    "format_names",
    "format_availability",
    "kind_for",
    "parse_markdown",
    "blocks_to_markdown",
    "blocks_to_html",
    "markdown_to_text",
    "read_document",
    "inspect_document",
    "summarize_document",
    "summarize_text",
    "preview_document",
    "convert_document",
    "verify_document",
    "ensure_verified",
    # templates
    "DocumentTemplate",
    "template_names",
    "list_templates",
    "get_template",
    "document_from_template",
    "spreadsheet_from_template",
    "presentation_from_template",
]
