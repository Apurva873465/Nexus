"""Image editing operations (Phase 7).

:class:`ImageEditor` performs the local, deterministic edits: resize, crop,
rotate, flip, format conversion, enhancement and background removal. All of the
CPU-bound work runs in a worker thread so the async API (and the agent) stays
responsive, mirroring the media editor's async surface.
"""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from .background import remove_background as _remove_background
from .engine import ImageEngine, format_from_path, parse_color
from .errors import ImageProcessingError, UnsupportedImageError
from .schemas import ImageAdjustments, ImageFormat

_RESAMPLE = Image.Resampling.LANCZOS


class ImageEditor:
    """Local image manipulation built on :class:`ImageEngine`."""

    def __init__(self, engine: ImageEngine, *, outputs_dir: Path | str | None = None) -> None:
        self.engine = engine
        self.outputs_dir = Path(outputs_dir) if outputs_dir else None

    # -- internals --------------------------------------------------------
    async def _run(self, func, *args, **kwargs):
        return await asyncio.to_thread(func, *args, **kwargs)

    def _load(self, source: Path | str) -> Image.Image:
        return self.engine.load(source)

    def _write(
        self,
        image: Image.Image,
        output: Path | str,
        *,
        fmt: ImageFormat | None,
        quality: int,
    ) -> Path:
        return self.engine.save(image, output, fmt=fmt, quality=quality)

    @staticmethod
    def _fit(
        image: Image.Image,
        width: int,
        height: int,
        *,
        fit: str,
        background: str,
    ) -> Image.Image:
        if width <= 0 or height <= 0:
            raise ImageProcessingError("Target width and height must be positive.")
        if fit == "stretch":
            return image.resize((width, height), _RESAMPLE)
        if fit not in {"contain", "cover"}:
            raise ImageProcessingError(f"Unknown fit mode '{fit}'. Use contain, cover or stretch.")
        ratio = (
            min(width / image.width, height / image.height)
            if fit == "contain"
            else max(width / image.width, height / image.height)
        )
        scaled = image.resize(
            (max(1, round(image.width * ratio)), max(1, round(image.height * ratio))), _RESAMPLE
        )
        if fit == "cover":
            left = max(0, (scaled.width - width) // 2)
            top = max(0, (scaled.height - height) // 2)
            return scaled.crop((left, top, left + width, top + height))
        has_alpha = scaled.mode in {"RGBA", "LA", "P"}
        mode = "RGBA" if has_alpha else "RGB"
        base = scaled.convert(mode)
        fill = parse_color(background) if has_alpha else parse_color(background)[:3]
        canvas = Image.new(mode, (width, height), fill)
        offset = ((width - base.width) // 2, (height - base.height) // 2)
        if has_alpha:
            canvas.alpha_composite(base, offset)
        else:
            canvas.paste(base, offset)
        return canvas

    # -- operations -------------------------------------------------------
    async def resize(
        self,
        source: Path | str,
        output: Path | str,
        *,
        width: int | None = None,
        height: int | None = None,
        fit: str = "contain",
        background: str = "#FFFFFF",
        fmt: ImageFormat | None = None,
        quality: int = 90,
    ) -> Path:
        def work() -> Path:
            image = self._load(source)
            if width and height:
                result = self._fit(image, int(width), int(height), fit=fit, background=background)
            elif width or height:
                if width:
                    new_w = int(width)
                    new_h = max(1, round(image.height * new_w / image.width))
                else:
                    new_h = int(height)  # type: ignore[arg-type]
                    new_w = max(1, round(image.width * new_h / image.height))
                result = image.resize((new_w, new_h), _RESAMPLE)
            else:
                raise ImageProcessingError("Provide a width and/or a height to resize.")
            return self._write(result, output, fmt=fmt, quality=quality)

        return await self._run(work)

    async def crop(
        self,
        source: Path | str,
        output: Path | str,
        *,
        x: int,
        y: int,
        width: int,
        height: int,
        fmt: ImageFormat | None = None,
        quality: int = 90,
    ) -> Path:
        def work() -> Path:
            image = self._load(source)
            if width <= 0 or height <= 0:
                raise ImageProcessingError("Crop width and height must be positive.")
            box = (int(x), int(y), int(x) + int(width), int(y) + int(height))
            if box[2] > image.width or box[3] > image.height:
                raise ImageProcessingError(
                    f"Crop box {box} is outside the image ({image.width}x{image.height})."
                )
            return self._write(image.crop(box), output, fmt=fmt, quality=quality)

        return await self._run(work)

    async def rotate(
        self,
        source: Path | str,
        output: Path | str,
        *,
        degrees: float,
        expand: bool = True,
        background: str = "#FFFFFF",
        fmt: ImageFormat | None = None,
        quality: int = 90,
    ) -> Path:
        def work() -> Path:
            image = self._load(source)
            if image.mode == "P":
                image = image.convert("RGBA" if "transparency" in image.info else "RGB")
            has_alpha = image.mode in {"RGBA", "LA"}
            fill = parse_color(background) if has_alpha else None
            result = image.rotate(
                float(degrees), resample=_RESAMPLE, expand=bool(expand), fillcolor=fill
            )
            return self._write(result, output, fmt=fmt, quality=quality)

        return await self._run(work)

    async def flip(
        self,
        source: Path | str,
        output: Path | str,
        *,
        direction: str = "horizontal",
        fmt: ImageFormat | None = None,
        quality: int = 90,
    ) -> Path:
        def work() -> Path:
            image = self._load(source)
            if direction == "horizontal":
                result = ImageOps.mirror(image)
            elif direction == "vertical":
                result = ImageOps.flip(image)
            else:
                raise ImageProcessingError(
                    f"Unknown flip direction '{direction}'. Use horizontal or vertical."
                )
            return self._write(result, output, fmt=fmt, quality=quality)

        return await self._run(work)

    async def convert(
        self,
        source: Path | str,
        output: Path | str,
        *,
        fmt: ImageFormat | None = None,
        quality: int = 90,
        target_width: int | None = None,
        target_height: int | None = None,
        max_width: int | None = None,
        max_height: int | None = None,
        fit: str = "contain",
        background: str = "#FFFFFF",
    ) -> Path:
        def work() -> Path:
            image = self._load(source)
            if target_width and target_height:
                image = self._fit(
                    image, int(target_width), int(target_height), fit=fit, background=background
                )
            elif max_width or max_height:
                image = image.copy()
                image.thumbnail(
                    (int(max_width or 10**6), int(max_height or 10**6)), _RESAMPLE
                )
            return self._write(image, output, fmt=fmt, quality=quality)

        return await self._run(work)

    async def enhance(
        self,
        source: Path | str,
        output: Path | str,
        *,
        adjustments: ImageAdjustments | dict[str, Any] | None = None,
        fmt: ImageFormat | None = None,
        quality: int = 90,
    ) -> Path:
        spec = (
            adjustments
            if isinstance(adjustments, ImageAdjustments)
            else ImageAdjustments(**(adjustments or {}))
        )

        def work() -> Path:
            image = self._load(source)
            result = _apply_adjustments(image, spec)
            return self._write(result, output, fmt=fmt, quality=quality)

        return await self._run(work)

    async def remove_background(
        self,
        source: Path | str,
        output: Path | str,
        *,
        method: str = "auto",
        tolerance: int = 30,
        feather: int = 1,
        iterations: int = 5,
        background: str | None = None,
        fmt: ImageFormat | None = None,
        quality: int = 90,
    ) -> Path:
        def work() -> Path:
            image = self._load(source)
            result = _remove_background(
                image,
                method=method,
                tolerance=int(tolerance),
                feather=int(feather),
                iterations=int(iterations),
            )
            if background:
                flat = self.engine.flatten(result, background)
                return self._write(flat, output, fmt=fmt, quality=quality)
            out_format = fmt or _safe_format(output, default=ImageFormat.PNG)
            if out_format in {ImageFormat.JPEG, ImageFormat.BMP}:
                # Opaque outputs cannot keep transparency; composite on white.
                result = self.engine.flatten(result, "#FFFFFF")
            return self._write(result, output, fmt=out_format, quality=quality)

        return await self._run(work)

    async def create_thumbnail(
        self,
        source: Path | str,
        output: Path | str,
        *,
        width: int = 320,
        height: int = 320,
        fit: str = "cover",
        fmt: ImageFormat | None = None,
        quality: int = 85,
        background: str = "#FFFFFF",
    ) -> Path:
        def work() -> Path:
            image = self._load(source)
            out_format = fmt or _safe_format(output, default=ImageFormat.JPEG)
            thumb = self._fit(image, int(width), int(height), fit=fit, background=background)
            return self._write(thumb, output, fmt=out_format, quality=quality)

        return await self._run(work)


def _safe_format(path: Path | str, *, default: ImageFormat) -> ImageFormat:
    try:
        return format_from_path(path)
    except UnsupportedImageError:
        return default


def _apply_adjustments(image: Image.Image, spec: ImageAdjustments) -> Image.Image:
    """Apply enhancement parameters in a deterministic order."""
    result = image
    has_alpha = result.mode in {"RGBA", "LA", "P"}
    if spec.auto_contrast:
        rgb = result.convert("RGB")
        rgb = ImageOps.autocontrast(rgb)
        result = _restore_alpha(rgb, result) if has_alpha else rgb
    if spec.equalize:
        rgb = result.convert("RGB")
        rgb = ImageOps.equalize(rgb)
        result = _restore_alpha(rgb, result) if has_alpha else rgb
    if spec.brightness is not None:
        result = ImageEnhance.Brightness(result).enhance(float(spec.brightness))
    if spec.contrast is not None:
        result = ImageEnhance.Contrast(result).enhance(float(spec.contrast))
    if spec.color is not None:
        result = ImageEnhance.Color(result).enhance(float(spec.color))
    if spec.sharpness is not None:
        result = ImageEnhance.Sharpness(result).enhance(float(spec.sharpness))
    if spec.gamma:
        gamma = max(0.01, float(spec.gamma))
        lut = [min(255, round(255 * ((i / 255) ** (1.0 / gamma)))) for i in range(256)]
        rgb = result.convert("RGB").point(lut * 3)
        result = _restore_alpha(rgb, result) if has_alpha else rgb
    if spec.grayscale:
        rgb = result.convert("L").convert("RGB")
        result = _restore_alpha(rgb, result) if has_alpha else rgb
    if spec.invert:
        rgb = ImageOps.invert(result.convert("RGB"))
        result = _restore_alpha(rgb, result) if has_alpha else rgb
    if spec.blur:
        result = result.filter(ImageFilter.GaussianBlur(float(spec.blur)))
    return result


def _restore_alpha(image: Image.Image, original: Image.Image) -> Image.Image:
    """Re-attach the original alpha channel to a re-composited image."""
    if original.mode not in {"RGBA", "LA", "P"}:
        return image
    result = image.convert("RGBA")
    result.putalpha(original.convert("RGBA").getchannel("A"))
    return result
