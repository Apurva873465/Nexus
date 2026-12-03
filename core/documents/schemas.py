"""Schemas for the document & productivity studio (Phase 9).

The studio works on three content shapes — rich documents (DOCX/PDF/TXT/MD),
spreadsheets (XLSX/CSV) and presentations (PPTX) — plus the metadata used to
inspect and verify produced files. All models are plain Pydantic so tools can
``model_dump`` them straight into a tool result.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class DocumentFormat(str, Enum):
    """Every format the studio can read or write."""

    PDF = "pdf"
    DOCX = "docx"
    XLSX = "xlsx"
    PPTX = "pptx"
    CSV = "csv"
    TXT = "txt"
    MD = "md"


class DocumentKind(str, Enum):
    """The broad family a format belongs to."""

    DOCUMENT = "document"        # DOCX, PDF, TXT, MD
    SPREADSHEET = "spreadsheet"  # XLSX, CSV
    PRESENTATION = "presentation"  # PPTX


class BlockKind(str, Enum):
    """The kind of a single block in a rich document."""

    HEADING = "heading"
    PARAGRAPH = "paragraph"
    BULLET = "bullet"
    NUMBER = "number"
    CODE = "code"
    QUOTE = "quote"
    TABLE = "table"


class Block(BaseModel):
    """One structural block of a rich document."""

    kind: BlockKind = BlockKind.PARAGRAPH
    text: str = ""
    level: int = 0                        # heading level (1-6)
    rows: list[list[str]] = Field(default_factory=list)  # table cells


class DocumentContent(BaseModel):
    """A rich document: an optional title plus ordered blocks."""

    title: str = ""
    blocks: list[Block] = Field(default_factory=list)
    author: str = ""
    subtitle: str = ""


class SheetData(BaseModel):
    """One worksheet: a name plus a rectangular grid of cells."""

    name: str = "Sheet1"
    rows: list[list[Any]] = Field(default_factory=list)
    header: bool = True


class SpreadsheetContent(BaseModel):
    """A workbook made of one or more worksheets."""

    title: str = ""
    sheets: list[SheetData] = Field(default_factory=list)


class SlideData(BaseModel):
    """One slide: a title, optional subtitle/bullets and speaker notes."""

    title: str = ""
    subtitle: str = ""
    bullets: list[str] = Field(default_factory=list)
    notes: str = ""


class PresentationContent(BaseModel):
    """A deck made of ordered slides."""

    title: str = ""
    subtitle: str = ""
    author: str = ""
    slides: list[SlideData] = Field(default_factory=list)


class DocumentInfo(BaseModel):
    """Metadata describing a document on disk."""

    path: str
    format: DocumentFormat
    kind: DocumentKind
    size_bytes: int
    title: str = ""
    # Rich documents / PDFs report a page count; PPTX the slide count; XLSX the
    # sheet count. ``None`` when the format has no such notion.
    pages: int | None = None
    slides: int | None = None
    sheets: int | None = None
    paragraphs: int | None = None
    words: int | None = None
    characters: int | None = None


class DocumentExtract(BaseModel):
    """The text + structure extracted from a document."""

    path: str
    format: DocumentFormat
    kind: DocumentKind
    text: str = ""
    title: str = ""
    blocks: list[Block] = Field(default_factory=list)
    sheets: list[SheetData] = Field(default_factory=list)
    slides: list[SlideData] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class ConversionResult(BaseModel):
    """The outcome of a document conversion."""

    source: str
    output: str
    source_format: DocumentFormat
    target_format: DocumentFormat
    size_bytes: int


class VerificationResult(BaseModel):
    """The outcome of verifying a produced document."""

    path: str
    format: DocumentFormat
    ok: bool
    size_bytes: int = 0
    checks: list[str] = Field(default_factory=list)
    problems: list[str] = Field(default_factory=list)


class SummaryResult(BaseModel):
    """An extractive summary of a document."""

    path: str
    summary: str
    word_count: int
    source_word_count: int
    sentences: list[str] = Field(default_factory=list)
