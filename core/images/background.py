"""Background removal (Phase 7).

Two local strategies, no external service required:

* **chroma key** — samples the image border, and makes every pixel close to
  that border colour transparent. Excellent for cut-outs on a solid backdrop.
* **grabCut** — OpenCV's iterative foreground/background segmentation. Slower
  but works on photographic backgrounds.

``method="auto"`` picks grabCut when OpenCV is available and falls back to the
chroma key otherwise. Both return an ``RGBA`` image with the background removed.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from PIL import Image, ImageFilter

from .engine import opencv_available
from .errors import ImageProcessingError, ImageProcessingUnavailableError


def _border_colors(array: Any, band: int) -> Any:
    """Stack the top/bottom/left/right *band* pixel rows' RGB values."""
    rgb = array[:, :, :3]
    return np.concatenate(
        [
            rgb[:band, :, :].reshape(-1, 3),
            rgb[-band:, :, :].reshape(-1, 3),
            rgb[:, :band, :].reshape(-1, 3),
            rgb[:, -band:, :].reshape(-1, 3),
        ]
    )


def chroma_key(
    image: Image.Image,
    *,
    tolerance: int = 30,
    feather: int = 1,
    band: int = 4,
) -> Image.Image:
    """Make border-coloured pixels transparent."""
    rgba = image.convert("RGBA")
    array = np.asarray(rgba).astype(np.int16)
    band = max(1, min(band, min(rgba.size) // 2 or 1))
    border = _border_colors(array, band).astype(np.float32)
    background = np.median(border, axis=0)
    distance = np.sqrt(((array[:, :, :3].astype(np.float32) - background) ** 2).sum(axis=2))
    alpha = np.clip((distance - tolerance) * (255.0 / max(1, tolerance)) * 4.0, 0, 255)
    out = array.copy()
    out[:, :, 3] = alpha.astype(np.int16)
    result = Image.fromarray(out.astype(np.uint8), "RGBA")
    if feather:
        result.putalpha(result.getchannel("A").filter(ImageFilter.GaussianBlur(feather)))
    return result


def grabcut(
    image: Image.Image,
    *,
    iterations: int = 5,
    margin: int = 8,
    feather: int = 1,
) -> Image.Image:
    """Segment the foreground with OpenCV grabCut and return an RGBA cut-out."""
    if not opencv_available():
        raise ImageProcessingUnavailableError(
            "grabCut background removal needs OpenCV: "
            "pip install opencv-python-headless"
        )
    import cv2  # type: ignore

    rgb = np.asarray(image.convert("RGB"))
    height, width = rgb.shape[:2]
    if min(height, width) < 3:
        raise ImageProcessingError("Image is too small for background removal.")
    margin = max(0, min(margin, min(height, width) // 4))
    mask = np.zeros((height, width), np.uint8)
    rect = (margin, margin, width - 2 * margin, height - 2 * margin)
    bgd_model = np.zeros((1, 65), np.float64)
    fgd_model = np.zeros((1, 65), np.float64)
    try:
        cv2.grabCut(
            rgb, mask, rect, bgd_model, fgd_model, max(1, iterations), cv2.GC_INIT_WITH_RECT
        )
    except Exception as exc:  # noqa: BLE001 - OpenCV raises cv2.error
        raise ImageProcessingError(f"Background removal failed: {exc}") from exc
    foreground = np.where(
        (mask == cv2.GC_FGD) | (mask == cv2.GC_PR_FGD), 255, 0
    ).astype(np.uint8)
    alpha = Image.fromarray(foreground, "L")
    if feather:
        alpha = alpha.filter(ImageFilter.GaussianBlur(feather))
    result = image.convert("RGBA")
    result.putalpha(alpha)
    return result


def remove_background(
    image: Image.Image,
    *,
    method: str = "auto",
    tolerance: int = 30,
    feather: int = 1,
    iterations: int = 5,
) -> Image.Image:
    """Remove the background with the requested strategy."""
    chosen = method.lower()
    if chosen == "auto":
        chosen = "grabcut" if opencv_available() else "chroma"
    if chosen == "chroma":
        return chroma_key(image, tolerance=tolerance, feather=feather)
    if chosen == "grabcut":
        return grabcut(image, iterations=iterations, feather=feather)
    raise ImageProcessingError(
        f"Unknown background-removal method '{method}'. Use auto, chroma or grabcut."
    )
