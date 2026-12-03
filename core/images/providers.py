"""Image-generation provider interfaces (Phase 7).

Two providers ship by default:

* :class:`LocalCanvasProvider` — a local, always-available generator that
  composes a real image (gradient + shapes + prompt caption) with Pillow. It
  makes the generation pipeline runnable end-to-end with no external service,
  mirroring the media studio's local title-card provider.
* :class:`ComfyUIProvider` — an interface to a configured ComfyUI (or any
  compatible) text-to-image endpoint. It stays *disabled until configured* and
  raises :class:`~core.images.errors.ImageGenerationError` otherwise, so Nexus
  never pretends to generate imagery it cannot.
"""

from __future__ import annotations

import hashlib
import json
import random
from abc import ABC, abstractmethod
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont

from .errors import ImageGenerationError
from .schemas import GenerationRequest

_COMMON_FONTS = (
    "C:/Windows/Fonts/arialbd.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/calibri.ttf",
    "C:/Windows/Fonts/verdana.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)


def find_system_font() -> str | None:
    """Return a usable TTF path, or None when none is installed."""
    for candidate in _COMMON_FONTS:
        if Path(candidate).exists():
            return candidate
    return None


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    path = find_system_font()
    if path:
        try:
            return ImageFont.truetype(path, size)
        except OSError:  # pragma: no cover - font file unreadable
            pass
    return ImageFont.load_default()


def _wrap(text: str, width: int) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        if len(current) + len(word) + 1 > width and current:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    if current:
        lines.append(current)
    return lines


class ImageProvider(ABC):
    """Generates a still image from a text prompt."""

    name: str = ""

    @property
    @abstractmethod
    def available(self) -> bool:
        """True when the provider can actually generate images."""

    @abstractmethod
    async def generate_image(
        self, request: GenerationRequest, output_path: Path | str
    ) -> Path:
        """Render *request* to *output_path* and return the written path."""


class LocalCanvasProvider(ImageProvider):
    """Deterministic, dependency-free local generator (Pillow only)."""

    name = "local-canvas"

    @property
    def available(self) -> bool:
        return True

    @staticmethod
    def _palette(seed: int) -> tuple[tuple[int, int, int], tuple[int, int, int], str]:
        rng = random.Random(seed)
        base_hue = rng.randrange(360)
        top = _hsv_to_rgb(base_hue, 0.55, 0.22)
        bottom = _hsv_to_rgb((base_hue + rng.randrange(40, 140)) % 360, 0.7, 0.55)
        accent = "#{:02X}{:02X}{:02X}".format(
            *_hsv_to_rgb((base_hue + 180) % 360, 0.8, 0.95)
        )
        return top, bottom, accent

    async def generate_image(
        self, request: GenerationRequest, output_path: Path | str
    ) -> Path:
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        width = max(16, int(request.width))
        height = max(16, int(request.height))
        seed = request.seed if request.seed is not None else _prompt_seed(request.prompt)
        rng = random.Random(seed)
        top, bottom, accent = self._palette(seed)

        canvas = Image.new("RGB", (width, height), top)
        draw = ImageDraw.Draw(canvas, "RGBA")
        # vertical gradient
        for y in range(height):
            blend = y / max(1, height - 1)
            draw.line(
                [(0, y), (width, y)],
                fill=(
                    round(top[0] + (bottom[0] - top[0]) * blend),
                    round(top[1] + (bottom[1] - top[1]) * blend),
                    round(top[2] + (bottom[2] - top[2]) * blend),
                ),
            )
        # a few translucent shapes driven by the seed
        for _ in range(rng.randint(4, 7)):
            radius = rng.randint(min(width, height) // 12, min(width, height) // 4)
            cx = rng.randint(0, width)
            cy = rng.randint(0, height)
            box = (cx - radius, cy - radius, cx + radius, cy + radius)
            colour = (*_hsv_to_rgb(rng.randrange(360), 0.6, 0.9), rng.randint(40, 120))
            if rng.random() < 0.5:
                draw.ellipse(box, fill=colour)
            else:
                draw.rectangle(box, fill=colour)

        # caption
        caption = request.prompt.strip() or "generated image"
        font_size = max(20, width // 22)
        font = _load_font(font_size)
        lines = _wrap(caption, max(12, width // (font_size // 2)))
        line_h = font_size + 8
        block_h = line_h * len(lines)
        y = max(16, height // 2 - block_h // 2)
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=font)
            x = (width - (bbox[2] - bbox[0])) // 2
            draw.text((x + 2, y + 2), line, font=font, fill=(0, 0, 0, 160))
            draw.text((x, y), line, font=font, fill=(245, 245, 250, 255))
            y += line_h
        draw.rectangle([(0, height - 8), (width, height)], fill=accent)

        canvas.save(target, format=_save_format(target))
        return target


class ComfyUIProvider(ImageProvider):
    """Interface to a configured ComfyUI/compatible text-to-image endpoint."""

    name = "comfyui"

    def __init__(self, base_url: str = "", *, timeout: float = 180.0) -> None:
        self.base_url = base_url.strip().rstrip("/")
        self.timeout = timeout

    @property
    def available(self) -> bool:
        return bool(self.base_url)

    async def generate_image(
        self, request: GenerationRequest, output_path: Path | str
    ) -> Path:
        if not self.available:
            raise ImageGenerationError(
                "No image-generation service is configured. Set NEXUS_IMAGE_GENERATION_URL "
                "(or register another image provider) to enable generated imagery."
            )
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "prompt": request.prompt,
            "negative_prompt": request.negative_prompt,
            "width": request.width,
            "height": request.height,
            "steps": request.steps,
            "seed": request.seed,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(f"{self.base_url}/prompt", json=payload)
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                raise ImageGenerationError(
                    f"Image generation failed: HTTP {exc.response.status_code}."
                ) from exc
        # A compat endpoint may return raw image bytes or a JSON descriptor.
        content_type = response.headers.get("content-type", "")
        if content_type.startswith("image/"):
            target.write_bytes(response.content)
        else:
            try:
                data = response.json()
            except ValueError as exc:
                raise ImageGenerationError(
                    "Image generation returned neither image bytes nor JSON."
                ) from exc
            image_b64 = data.get("image") or data.get("b64_json")
            if image_b64:
                import base64

                target.write_bytes(base64.b64decode(image_b64))
            else:
                target.write_bytes(json.dumps(data).encode("utf-8"))
        return target


class ImageProviderManager:
    """Selects an image-generation provider (defaulting to the local canvas)."""

    def __init__(
        self,
        providers: list[ImageProvider] | None = None,
        *,
        default: str | None = None,
    ) -> None:
        self._providers: dict[str, ImageProvider] = {}
        self._default = default
        for provider in providers or []:
            self.register(provider)

    def register(self, provider: ImageProvider) -> None:
        if not provider.name:
            raise ValueError("Image provider must define a non-empty name.")
        self._providers[provider.name] = provider
        if self._default is None:
            self._default = provider.name

    def set_default(self, name: str) -> None:
        if name not in self._providers:
            raise KeyError(f"Unknown image provider '{name}'.")
        self._default = name

    @property
    def default_provider(self) -> str | None:
        return self._default

    def get(self, name: str | None = None) -> ImageProvider:
        key = name or self._default
        if key is None or key not in self._providers:
            raise ImageGenerationError("No image-generation provider is configured.")
        return self._providers[key]

    def has(self, name: str) -> bool:
        return name in self._providers

    def list_providers(self) -> list[dict[str, object]]:
        return [
            {"name": p.name, "available": p.available, "default": p.name == self._default}
            for p in self._providers.values()
        ]


def _prompt_seed(prompt: str) -> int:
    digest = hashlib.sha256(prompt.encode("utf-8")).hexdigest()
    return int(digest[:8], 16)


def _hsv_to_rgb(hue: float, saturation: float, value: float) -> tuple[int, int, int]:
    import colorsys

    r, g, b = colorsys.hsv_to_rgb((hue % 360) / 360.0, saturation, value)
    return round(r * 255), round(g * 255), round(b * 255)


def _save_format(path: Path) -> str:
    suffix = path.suffix.lstrip(".").lower()
    return {"jpg": "JPEG", "jpeg": "JPEG", "webp": "WEBP", "bmp": "BMP"}.get(
        suffix, "PNG"
    )
