"""Error hierarchy for the document studio (Phase 9)."""

from __future__ import annotations


class DocumentError(Exception):
    """Base class for every document-subsystem failure."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class DocumentNotFoundError(DocumentError):
    """A document file could not be located."""


class UnsupportedDocumentError(DocumentError):
    """The document is not of a supported format or kind."""


class DocumentReadError(DocumentError):
    """A document could not be read or parsed."""


class DocumentWriteError(DocumentError):
    """A document could not be written to the requested format."""


class DocumentConversionError(DocumentError):
    """A conversion between two document formats failed or is unsupported."""


class DocumentVerificationError(DocumentError):
    """A produced document failed output verification."""


class DocumentLibraryError(DocumentError):
    """A required local library (python-docx/openpyxl/...) is not installed."""
