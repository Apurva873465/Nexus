"""Error hierarchy for the media studio (Phase 6)."""

from __future__ import annotations


class MediaError(Exception):
    """Base class for every media-subsystem failure."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class FFmpegNotFoundError(MediaError):
    """FFmpeg/ffprobe could not be located on this machine."""


class FFmpegError(MediaError):
    """An FFmpeg/ffprobe invocation failed."""

    def __init__(self, message: str, *, command: str = "", stderr: str = "") -> None:
        super().__init__(message)
        self.command = command
        self.stderr = stderr


class MediaProbeError(MediaError):
    """A media file could not be inspected."""


class UnsupportedMediaError(MediaError):
    """The supplied media is not of a supported kind."""


class RenderError(MediaError):
    """A render job failed to start or complete."""


class TTSUnavailableError(MediaError):
    """The requested text-to-speech provider is not available."""


class AssetGenerationError(MediaError):
    """An image/video asset-generation integration is not configured."""
