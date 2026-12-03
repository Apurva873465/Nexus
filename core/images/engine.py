"""The image engine (Phase 7).

A Pillow-based engine for loading, inspecting, converting and writing still
images, with an optional OpenCV/Numpy bridge used by the heavier operations
(background removal, inpainting). Pillow is required; OpenCV and Numpy are
optional and every feature that needs them reports its own availability.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import PIL
from PIL import Image, ImageColor, ImageOps

from .errors import (
    ImageInspectionError,
    ImageProcessingError,
    ImageProcessingUnavailableError,
    UnsupportedImageError,
)
from .schemas import ColorSwatch, ImageFormat, ImageInfo

logger = logging.getLogger("nexus.images")

# Pillow save options keyed by our format enum.
_PIL_FORMAT = {
    ImageFormat.PNG: "PNG",
    ImageFormat.JPEG: "JPEG",
    ImageFormat.WEBP: "WEBP",
    ImageFormat.BMP: "BMP",
    ImageFormat.GIF: "GIF",
    ImageFormat.TIFF: "TIFF",
    ImageFormat.ICO: "ICO",
}

# Formats that cannot carry an alpha channel.
_OPAQUE = {ImageFormat.JPEG, ImageFormat.BMP}

_EXTENSION = {
    "png": ImageFormat.PNG,
    "jpg": ImageFormat.JPEG,
    "jpeg": ImageFormat.JPEG,
    "webp": ImageFormat.WEBP,
    "bmp": ImageFormat.BMP,
    "gif": ImageFormat.GIF,
    "tif": ImageFormat.TIFF,
    "tiff": ImageFormat.TIFF,
    "ico": ImageFormat.ICO,
}


def _try_import_cv2() -> Any | None:
    try:  # pragma: no cover - import guarded by availability
        import cv2  # type: ignore

        return cv2
    except Exception:  # noqa: BLE001 - any failure means "unavailable"
        return None


def _try_import_numpy() -> Any | None:
    try:  # pragma: no cover - import guarded by availability
        import numpy  # type: ignore

        return numpy
    except Exception:  # noqa: BLE001 - any failure means "unavailable"
        return None


_cv2 = _try_import_cv2()
_np = _try_import_numpy()


def opencv_available() -> bool:
    """True when OpenCV is importable (needed for bg-removal/inpainting)."""
    return _cv2 is not None


def numpy_available() -> bool:
    """True when Numpy is importable (needed for the array bridge)."""
    return _np is not None


def format_from_path(path: Path | str) -> ImageFormat:
    """Infer an :class:`ImageFormat` from a file extension."""
    suffix = Path(path).suffix.lstrip(".").lower()
    try:
        return _EXTENSION[suffix]
    except KeyError as exc:
        raise UnsupportedImageError(
            f"Cannot infer an image format from '{path}' (extension '.{suffix}')."
        ) from exc


def parse_color(value: str | tuple[int, int, int], *, alpha: int = 255) -> tuple[int, int, int, int]:
    """Parse a colour string (hex or name) into an RGBA tuple."""
    if isinstance(value, tuple):
        return (value[0], value[1], value[2], alpha)
    text = value.strip()
    try:
        rgb = ImageColor.getrgb(text)
    except ValueError as exc:
        raise ImageProcessingError(f"Unrecognised colour '{value}'.") from exc
    if len(rgb) == 4:
        return rgb  # type: ignore[return-value]
    return (rgb[0], rgb[1], rgb[2], alpha)


class ImageEngine:
    """Loads, inspects, converts and saves images with Pillow."""

    def __init__(self, *, default_format: ImageFormat = ImageFormat.PNG) -> None:
        self.default_format = default_format

    # -- availability -----------------------------------------------------
    @property
    def available(self) -> bool:
        return True  # Pillow is a hard dependency of this package.

    @property
    def opencv(self) -> bool:
        return opencv_available()

    @property
    def numpy(self) -> bool:
        return numpy_available()

    def status(self) -> dict[str, object]:
        return {
            "available": self.available,
            "pillow": getattr(PIL, "__version__", "unknown"),
            "opencv": self.opencv,
            "numpy": self.numpy,
            "formats": [f.value for f in ImageFormat],
            "registered": sorted(Image.registered_extensions().keys()),
        }

    # -- loading / saving -------------------------------------------------
    def load(self, path: Path | str, *, apply_orientation: bool = True) -> Image.Image:
        """Open an image, keeping the file handle alive on the returned copy."""
        source = Path(path)
        if not source.exists():
            raise ImageInspectionError(f"Image not found: {source}")
        try:
            with Image.open(source) as handle:
                handle.load()
                image = handle.copy()
                info = dict(handle.info)
        except UnsupportedImageError:
            raise
        except Exception as exc:  # noqa: BLE001 - normalise Pillow errors
            raise ImageInspectionError(f"Could not read image '{source}': {exc}") from exc
        image.info.update(info)
        if apply_orientation:
            image = ImageOps.exif_transpose(image)
        return image

    def save(
        self,
        image: Image.Image,
        path: Path | str,
        *,
        fmt: ImageFormat | None = None,
        quality: int = 90,
        optimize: bool = True,
    ) -> Path:
        """Write *image* to *path*, flattening alpha for opaque formats."""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        out_format = fmt or format_from_path(target)
        prepared = image
        if out_format in _OPAQUE and prepared.mode in {"RGBA", "LA", "P"}:
            prepared = self.flatten(prepared)
        elif out_format in _OPAQUE and prepared.mode == "P":
            prepared = prepared.convert("RGB")

        options: dict[str, Any] = {}
        if out_format in {ImageFormat.JPEG, ImageFormat.WEBP}:
            options["quality"] = max(1, min(100, int(quality)))
        if out_format in {ImageFormat.PNG, ImageFormat.WEBP}:
            options["optimize"] = optimize
        try:
            prepared.save(target, format=_PIL_FORMAT[out_format], **options)
        except Exception as exc:  # noqa: BLE001 - normalise Pillow errors
            raise ImageProcessingError(f"Could not write '{target}': {exc}") from exc
        return target

    # -- helpers ----------------------------------------------------------
    @staticmethod
    def flatten(image: Image.Image, background: str = "#FFFFFF") -> Image.Image:
        """Composite an alpha image onto an opaque background."""
        rgba = image.convert("RGBA")
        canvas = Image.new("RGBA", rgba.size, parse_color(background))
        canvas.alpha_composite(rgba)
        return canvas.convert("RGB")

    @staticmethod
    def require_opencv(feature: str) -> Any:
        """Return the cv2 module, or raise a clear error."""
        if _cv2 is None:
            raise ImageProcessingUnavailableError(
                f"'{feature}' needs OpenCV, which is not installed. "
                "Install it with: pip install opencv-python-headless"
            )
        return _cv2

    @staticmethod
    def require_numpy(feature: str) -> Any:
        if _np is None:
            raise ImageProcessingUnavailableError(
                f"'{feature}' needs Numpy, which is not installed. "
                "Install it with: pip install numpy"
            )
        return _np

    def to_numpy(self, image: Image.Image) -> Any:
        """Convert a Pillow image to a numpy array (RGB or RGBA)."""
        np = self.require_numpy("array conversion")
        return np.asarray(image.convert("RGBA" if image.mode in {"RGBA", "LA", "P"} else "RGB"))

    def from_numpy(self, array: Any, *, mode: str = "RGB") -> Image.Image:
        """Convert a numpy array back to a Pillow image."""
        self.require_numpy("array conversion")
        return Image.fromarray(array, mode)

    # -- inspection -------------------------------------------------------
    def inspect(self, path: Path | str, *, colors: int = 5) -> ImageInfo:
        """Return structured metadata (and dominant colours) for an image."""
        source = Path(path)
        image = self.load(source, apply_orientation=False)
        info = image.info
        fmt = (info.get("format") or image.format) or format_from_path(source).value.upper()
        frames = getattr(image, "n_frames", 1)
        width, height = image.size
        dpi = info.get("dpi")
        has_alpha = image.mode in {"RGBA", "LA", "PA"} or "transparency" in info
        if width and height:
            if width > height:
                orientation = "landscape"
            elif height > width:
                orientation = "portrait"
            else:
                orientation = "square"
            aspect = round(width / height, 4)
        else:
            orientation, aspect = "unknown", None
        return ImageInfo(
            path=str(source),
            format=str(fmt).upper(),
            mode=image.mode,
            width=width,
            height=height,
            size_bytes=source.stat().st_size if source.exists() else None,
            has_alpha=has_alpha,
            animated=frames > 1,
            frames=frames,
            dpi=tuple(dpi) if dpi else None,  # type: ignore[arg-type]
            aspect_ratio=aspect,
            orientation=orientation,
            dominant_colors=self._dominant_colors(image, colors),
            exif=self._read_exif(image),
        )

    def _dominant_colors(self, image: Image.Image, count: int) -> list[ColorSwatch]:
        if count <= 0:
            return []
        try:
            sample = self.flatten(image).resize((96, 96))
            quantized = sample.quantize(colors=count, method=Image.Quantize.MEDIANCUT)
            palette = quantized.getpalette() or []
            counts = sorted(quantized.getcolors() or [], reverse=True)
            total = sum(c for c, _ in counts) or 1
            swatches: list[ColorSwatch] = []
            for population, index in counts:
                base = index * 3
                rgb = (palette[base], palette[base + 1], palette[base + 2])
                swatches.append(
                    ColorSwatch(
                        hex="#{:02X}{:02X}{:02X}".format(*rgb),
                        rgb=rgb,
                        population=round(population / total, 4),
                    )
                )
            return swatches
        except Exception:  # noqa: BLE001 - colour analysis is best-effort
            return []

    @staticmethod
    def _read_exif(image: Image.Image) -> dict[str, Any]:
        try:
            from PIL.ExifTags import TAGS

            exif = image.getexif()
        except Exception:  # noqa: BLE001
            return {}
        result: dict[str, Any] = {}
        for tag_id, value in (exif or {}).items():
            name = TAGS.get(tag_id, str(tag_id))
            if isinstance(value, bytes):
                continue
            result[str(name)] = value if isinstance(value, (int, float, str)) else str(value)
        return result


def inspect_image(path: Path | str, *, colors: int = 5) -> ImageInfo:
    """Module-level convenience wrapper around :meth:`ImageEngine.inspect`."""
    return ImageEngine().inspect(path, colors=colors)
