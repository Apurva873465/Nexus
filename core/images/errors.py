"""Error hierarchy for the image studio (Phase 7)."""

from __future__ import annotations


class ImageError(Exception):
    """Base class for every image-subsystem failure."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class ImageNotFoundError(ImageError):
    """An image file could not be located."""


class ImageInspectionError(ImageError):
    """An image file could not be inspected (unreadable or unsupported)."""


class UnsupportedImageError(ImageError):
    """The supplied image is not of a supported format or kind."""


class ImageProcessingError(ImageError):
    """An image operation (resize/crop/enhance/...) failed."""


class ImageProcessingUnavailableError(ImageError):
    """A required local library (Pillow/OpenCV) is not installed."""


class ImageGenerationError(ImageError):
    """An image-generation integration is not configured or failed."""


class ImageExportError(ImageError):
    """An image could not be written to the requested format/profile."""
