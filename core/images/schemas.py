"""Typed schemas for the image studio (Phase 7)."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class ImageFormat(str, Enum):
    """Still-image container formats Nexus can read and write."""

    PNG = "png"
    JPEG = "jpeg"
    WEBP = "webp"
    BMP = "bmp"
    GIF = "gif"
    TIFF = "tiff"
    ICO = "ico"


class ColorSwatch(BaseModel):
    """A dominant colour in an image, with its share of the pixels."""

    hex: str
    rgb: tuple[int, int, int]
    population: float = 0.0


class ImageInfo(BaseModel):
    """Structured metadata for an image file."""

    path: str
    format: str | None = None
    mode: str | None = None
    width: int = 0
    height: int = 0
    size_bytes: int | None = None
    has_alpha: bool = False
    animated: bool = False
    frames: int = 1
    dpi: tuple[float, float] | None = None
    aspect_ratio: float | None = None
    orientation: str = "landscape"
    dominant_colors: list[ColorSwatch] = Field(default_factory=list)
    exif: dict[str, Any] = Field(default_factory=dict)

    @property
    def resolution(self) -> tuple[int, int]:
        return self.width, self.height

    def summary(self) -> str:
        """One-line human summary used in tool output."""
        bits = [f"{self.path} ({self.format or '?'} {self.width}x{self.height} {self.mode}"]
        if self.has_alpha:
            bits.append(" alpha")
        if self.animated:
            bits.append(f" {self.frames} frames")
        if self.size_bytes:
            bits.append(f" {self.size_bytes // 1024} KiB")
        return "".join(bits) + ")"


class ImageAdjustments(BaseModel):
    """Photo-enhancement parameters. Any left unset is not applied."""

    brightness: float | None = Field(None, description="Factor; 1.0 = unchanged.")
    contrast: float | None = Field(None, description="Factor; 1.0 = unchanged.")
    color: float | None = Field(None, description="Colour saturation factor; 1.0 = unchanged.")
    sharpness: float | None = Field(None, description="Sharpness factor; 1.0 = unchanged.")
    blur: float | None = Field(None, description="Gaussian blur radius in pixels.")
    grayscale: bool = False
    invert: bool = False
    auto_contrast: bool = False
    equalize: bool = False
    gamma: float | None = Field(None, description="Gamma correction (>0).")

    @property
    def is_empty(self) -> bool:
        return not any(
            [
                self.brightness,
                self.contrast,
                self.color,
                self.sharpness,
                self.blur,
                self.gamma,
                self.grayscale,
                self.invert,
                self.auto_contrast,
                self.equalize,
            ]
        )


class ImageExportProfile(BaseModel):
    """A named, reusable image encode target (format + size + quality)."""

    name: str
    description: str
    format: ImageFormat = ImageFormat.PNG
    quality: int = 90
    max_width: int | None = None
    max_height: int | None = None
    fit: str = "contain"  # contain | cover | stretch
    background: str = "#FFFFFF"
    optimize: bool = True
    target_width: int | None = None
    target_height: int | None = None


class ImageCapability(BaseModel):
    """A named use-case preset (poster, logo, social graphic, ...)."""

    name: str
    description: str
    kind: str = "create"  # create | edit
    profile: str = "png"
    width: int = 1080
    height: int = 1080
    background: str = "#FFFFFF"
    prompt_style: str = ""
    remove_background: bool = False
    enhance: bool = False
    notes: str = ""


class ThumbnailSpec(BaseModel):
    """A resolved thumbnail request (target box + fit strategy)."""

    width: int
    height: int
    fit: str = "cover"
    format: ImageFormat = ImageFormat.JPEG
    quality: int = 85


class GenerationRequest(BaseModel):
    """A single image-generation request handed to a provider."""

    prompt: str
    negative_prompt: str = ""
    width: int = 1024
    height: int = 1024
    steps: int = 20
    seed: int | None = None
    style: str = ""
    provider: str | None = None


class GenerationResult(BaseModel):
    """The outcome of one image-generation call."""

    path: str
    provider: str
    prompt: str
    width: int
    height: int
    seed: int | None = None


class BatchGenerationResult(BaseModel):
    """The outcome of a batch/variation generation run."""

    produced: list[GenerationResult] = Field(default_factory=list)
    failures: list[dict[str, str]] = Field(default_factory=list)
    provider: str = ""

    @property
    def count(self) -> int:
        return len(self.produced)
