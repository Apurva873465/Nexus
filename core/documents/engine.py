"""The document engine (Phase 9).

A thin façade that ties the readers, writers, templates, preview, conversion,
summarisation and verification helpers together behind one object, mirroring
the Phase 6 media engine and Phase 7 image engine. Tools reach it through
``context.metadata['runtime'].documents.engine``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from . import readers as _readers
from . import writers as _writers
from .errors import UnsupportedDocumentError
from .formats import (
    format_availability,
    format_from_path,
    format_names,
    kind_for,
)
from .schemas import (
    ConversionResult,
    DocumentContent,
    DocumentExtract,
    DocumentFormat,
    DocumentInfo,
    DocumentKind,
    PresentationContent,
    SheetData,
    SpreadsheetContent,
    SummaryResult,
    VerificationResult,
)
from .templates import DocumentTemplate, template_names
from .verify import ensure_verified


@dataclass
class DocumentEngine:
    """Load/write/convert/verify documents of every supported format."""

    outputs_dir: Path
    templates: list[DocumentTemplate] = field(default_factory=list)

    # -- diagnostics ------------------------------------------------------
    @property
    def available(self) -> bool:
        return any(entry["available"] for entry in format_availability().values())

    def status(self) -> dict[str, object]:
        report = format_availability()
        return {
            "available": self.available,
            "formats": format_names(),
            "libraries": report,
            "templates": template_names(),
            "outputs": str(self.outputs_dir),
        }

    # -- creation ---------------------------------------------------------
    def create_document(
        self,
        path: Path,
        content: DocumentContent,
        *,
        fmt: DocumentFormat | None = None,
    ) -> DocumentInfo:
        target_fmt = fmt or format_from_path(path)
        if kind_for(target_fmt) is not DocumentKind.DOCUMENT:
            raise UnsupportedDocumentError(f"'{target_fmt.value}' is not a rich-document format.")
        if target_fmt is DocumentFormat.DOCX:
            _writers.write_docx(path, content)
        elif target_fmt is DocumentFormat.PDF:
            _writers.write_pdf(path, content)
        elif target_fmt is DocumentFormat.MD:
            _writers.write_text(path, content, as_markdown=True)
        elif target_fmt is DocumentFormat.TXT:
            _writers.write_text(path, content, as_markdown=False)
        else:  # pragma: no cover - guarded by the kind check above
            raise UnsupportedDocumentError(f"Cannot write documents as {target_fmt.value}.")
        ensure_verified(path)
        return self.inspect(path)

    def create_spreadsheet(
        self,
        path: Path,
        content: SpreadsheetContent,
        *,
        fmt: DocumentFormat | None = None,
    ) -> DocumentInfo:
        target_fmt = fmt or format_from_path(path)
        if kind_for(target_fmt) is not DocumentKind.SPREADSHEET:
            raise UnsupportedDocumentError(f"'{target_fmt.value}' is not a spreadsheet format.")
        if target_fmt is DocumentFormat.XLSX:
            _writers.write_xlsx(path, content)
        elif target_fmt is DocumentFormat.CSV:
            sheet = content.sheets[0] if content.sheets else SheetData()
            _writers.write_csv(path, sheet)
        else:  # pragma: no cover
            raise UnsupportedDocumentError(f"Cannot write spreadsheets as {target_fmt.value}.")
        ensure_verified(path)
        return self.inspect(path)

    def create_presentation(self, path: Path, content: PresentationContent) -> DocumentInfo:
        _writers.write_pptx(path, content)
        ensure_verified(path)
        return self.inspect(path)

    def export_markdown(
        self,
        path: Path,
        *,
        content: DocumentContent | None = None,
        source: Path | None = None,
        title: str = "",
    ) -> DocumentInfo:
        if content is None:
            if source is None:
                raise UnsupportedDocumentError("export_markdown needs either content or a source file.")
            extract = self.read(source)
            content = DocumentContent(title=title or extract.title, blocks=extract.blocks)
        if title:
            content.title = title
        _writers.write_text(path, content, as_markdown=True)
        ensure_verified(path)
        return self.inspect(path)

    # -- reading ----------------------------------------------------------
    def read(self, path: Path | str) -> DocumentExtract:
        return _readers.read_document(path)

    def inspect(self, path: Path | str) -> DocumentInfo:
        return _readers.inspect_document(path)

    def summarize(self, path: Path | str, *, sentences: int = 5) -> SummaryResult:
        from .summarize import summarize_document

        return summarize_document(path, sentences=sentences)

    def preview(self, path: Path | str, *, max_chars: int = 2000, save_html: Path | None = None) -> dict:
        from .preview import preview_document

        return preview_document(path, max_chars=max_chars, save_html=save_html)

    def convert(
        self,
        source: Path | str,
        output: Path | str,
        *,
        target_format: DocumentFormat | None = None,
    ) -> ConversionResult:
        from .convert import convert_document

        return convert_document(source, output, target_format=target_format)

    def verify(self, path: Path | str) -> VerificationResult:
        from .verify import verify_document

        return verify_document(path)

    # -- templates --------------------------------------------------------
    def template(self, name: str) -> DocumentTemplate:
        from .templates import get_template

        return get_template(name)
