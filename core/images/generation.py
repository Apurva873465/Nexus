"""Prompt-driven image generation (Phase 7).

Wraps an :class:`~core.images.providers.ImageProviderManager` with the higher
level workflows the agent needs: single generation, prompt composition, batch
generation, seeded variations, and the local inpainting / outpainting edits.
"""

from __future__ import annotations

import logging
from pathlib import Path

from .engine import ImageEngine
from .errors import ImageProcessingError
from .providers import ImageProviderManager
from .schemas import (
    BatchGenerationResult,
    GenerationRequest,
    GenerationResult,
    ImageFormat,
)

logger = logging.getLogger("nexus.images")


def build_prompt(
    subject: str,
    *,
    style: str = "",
    negative_prompt: str = "",
    capability: object | None = None,
    extra: str = "",
) -> GenerationRequest:
    """Compose a :class:`GenerationRequest` from a subject and optional style.

    ``capability`` may be an :class:`~core.images.schemas.ImageCapability`; when
    supplied, its prompt style, size and background provide sensible defaults.
    """
    parts = [subject.strip()]
    cap_style = getattr(capability, "prompt_style", "") if capability is not None else ""
    for fragment in (cap_style, style, extra):
        if fragment and fragment.strip():
            parts.append(fragment.strip())
    prompt = ", ".join(parts)
    width = getattr(capability, "width", 0) or 1024
    height = getattr(capability, "height", 0) or 1024
    return GenerationRequest(
        prompt=prompt,
        negative_prompt=negative_prompt,
        width=int(width),
        height=int(height),
    )


async def generate_image(
    manager: ImageProviderManager,
    output_path: Path | str,
    *,
    request: GenerationRequest,
) -> GenerationResult:
    """Generate a single image through the selected provider."""
    provider = manager.get(request.provider)
    if not provider.available:
        from .errors import ImageGenerationError

        raise ImageGenerationError(
            f"Image provider '{provider.name}' is not available (configure a generation service)."
        )
    written = await provider.generate_image(request, output_path)
    return GenerationResult(
        path=str(written),
        provider=provider.name,
        prompt=request.prompt,
        width=request.width,
        height=request.height,
        seed=request.seed,
    )


async def batch_generate(
    manager: ImageProviderManager,
    out_dir: Path | str,
    prompts: list[str],
    *,
    width: int = 1024,
    height: int = 1024,
    steps: int = 20,
    seed: int | None = None,
    provider: str | None = None,
    name_prefix: str = "image",
    fmt: str = "png",
    style: str = "",
) -> BatchGenerationResult:
    """Generate one image per prompt, recording per-item failures."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    result = BatchGenerationResult(provider=provider or (manager.default_provider or ""))
    for index, prompt in enumerate(prompts):
        target = directory / f"{name_prefix}-{index + 1:02d}.{fmt.lstrip('.')}"
        request = GenerationRequest(
            prompt=build_prompt(prompt, style=style).prompt if style else prompt,
            width=int(width),
            height=int(height),
            steps=int(steps),
            seed=(None if seed is None else int(seed) + index),
            provider=provider,
        )
        try:
            written = await generate_image(manager, target, request=request)
            result.produced.append(written)
        except Exception as exc:  # noqa: BLE001 - a batch records per-item failures
            result.failures.append({"prompt": prompt, "error": str(exc)})
    return result


async def generate_variations(
    manager: ImageProviderManager,
    out_dir: Path | str,
    prompt: str,
    *,
    count: int = 4,
    base_seed: int | None = None,
    width: int = 1024,
    height: int = 1024,
    steps: int = 20,
    provider: str | None = None,
    name_prefix: str = "variation",
    fmt: str = "png",
) -> BatchGenerationResult:
    """Generate *count* seeded variations of one prompt."""
    if count < 1:
        raise ImageProcessingError("Variation count must be at least 1.")
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    seed = base_seed if base_seed is not None else 1000
    result = BatchGenerationResult(provider=provider or (manager.default_provider or ""))
    for index in range(count):
        target = directory / f"{name_prefix}-{index + 1:02d}.{fmt.lstrip('.')}"
        request = GenerationRequest(
            prompt=prompt,
            width=int(width),
            height=int(height),
            steps=int(steps),
            seed=int(seed) + index,
            provider=provider,
        )
        try:
            written = await generate_image(manager, target, request=request)
            result.produced.append(written)
        except Exception as exc:  # noqa: BLE001 - a batch records per-item failures
            result.failures.append({"prompt": prompt, "error": str(exc)})
    return result


# --------------------------------------------------------------------------
# inpainting / outpainting (local, OpenCV)
# --------------------------------------------------------------------------
def inpaint(
    engine: ImageEngine,
    source: Path | str,
    mask: Path | str | None,
    output: Path | str,
    *,
    radius: int = 3,
    method: str = "telea",
    box: tuple[int, int, int, int] | None = None,
    quality: int = 90,
) -> Path:
    """Fill a masked region of *source* using OpenCV's content-aware inpaint.

    Supply either a *mask* image (white = region to fill) or a *box*
    ``(x, y, width, height)`` region.
    """
    cv2 = ImageEngine.require_opencv("inpainting")
    np = ImageEngine.require_numpy("inpainting")
    from PIL import Image as PILImage

    image = engine.load(source).convert("RGB")
    array = np.asarray(image)

    if mask is not None:
        mask_image = engine.load(mask).convert("L")
        if mask_image.size != image.size:
            mask_image = mask_image.resize(image.size)
        mask_array = np.where(np.asarray(mask_image) > 127, 255, 0).astype(np.uint8)
    elif box is not None:
        x, y, w, h = (int(v) for v in box)
        mask_array = np.zeros(array.shape[:2], np.uint8)
        mask_array[max(0, y) : y + h, max(0, x) : x + w] = 255
    else:
        raise ImageProcessingError("Inpainting needs either a mask image or a box region.")

    flags = cv2.INPAINT_NS if method.lower() == "ns" else cv2.INPAINT_TELEA
    filled = cv2.inpaint(array, mask_array, max(1, int(radius)), flags)
    result = PILImage.fromarray(filled, "RGB")
    return engine.save(result, output, quality=quality)


def outpaint(
    engine: ImageEngine,
    source: Path | str,
    output: Path | str,
    *,
    extend: int = 128,
    mode: str = "extend",
    radius: int = 5,
    quality: int = 90,
) -> Path:
    """Grow the canvas by *extend* pixels on every side.

    ``mode="extend"`` edge-replicates the border and content-aware fills it, so
    the result is a seamless enlargement. ``mode="reflect"`` mirrors the edges
    instead (sharper, more obviously mirrored).
    """
    cv2 = ImageEngine.require_opencv("outpainting")
    np = ImageEngine.require_numpy("outpainting")
    from PIL import Image as PILImage

    pad = max(1, int(extend))
    image = engine.load(source).convert("RGB")
    array = np.asarray(image)
    if mode not in {"extend", "reflect"}:
        raise ImageProcessingError(f"Unknown outpaint mode '{mode}'. Use extend or reflect.")
    padded = np.pad(
        array, ((pad, pad), (pad, pad), (0, 0)), mode="edge" if mode == "extend" else "reflect"
    )
    mask = np.ones(padded.shape[:2], np.uint8) * 255
    mask[pad : pad + array.shape[0], pad : pad + array.shape[1]] = 0
    filled = cv2.inpaint(padded, mask, max(1, int(radius)), cv2.INPAINT_TELEA)
    result = PILImage.fromarray(filled, "RGB")
    return engine.save(result, output, quality=quality)


def default_output_name(prefix: str, fmt: ImageFormat = ImageFormat.PNG) -> str:
    """A timestamped default output name for generated images."""
    import uuid

    return f"{prefix}-{uuid.uuid4().hex[:8]}.{fmt.value}"


__all__ = [
    "build_prompt",
    "generate_image",
    "batch_generate",
    "generate_variations",
    "inpaint",
    "outpaint",
    "default_output_name",
]
