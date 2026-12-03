"""Image/video asset generation interfaces (Phase 6, Step B).

Two kinds of provider live here:

* :class:`TitleCardProvider` — a *local*, always-available generator that
  renders a real still (gradient background + title text) with FFmpeg. It lets
  the automated-video pipeline run end-to-end with no external service.
* :class:`ComfyUIProvider` — an interface to a configured ComfyUI (or any
  compatible) endpoint. It is *disabled until configured* and raises
  :class:`~core.media.errors.AssetGenerationError` otherwise, so Nexus never
  pretends to generate imagery it cannot.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from pathlib import Path

import httpx

from .errors import AssetGenerationError
from .ffmpeg import FFmpegClient, escape_filter_path

_ESCAPE_CHARS = ("\\", "'", ":", "%", ",", ";", "[", "]")

_COMMON_FONTS = (
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/calibri.ttf",
    "C:/Windows/Fonts/tahoma.ttf",
    "C:/Windows/Fonts/verdana.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)


def find_system_font() -> str | None:
    """Return a usable TTF path, or None when none is installed."""
    for candidate in _COMMON_FONTS:
        if Path(candidate).exists():
            return candidate
    return None


def _font_option() -> str:
    """An explicit ``fontfile=`` drawtext option when a font can be located.

    Passing an explicit font file avoids the fontconfig cache (which may be
    read-only in sandboxed environments) and guarantees text actually renders.
    """
    font = find_system_font()
    if font is None:
        return ""
    return f":fontfile={escape_filter_path(font)}"


def _drawtext_escape(text: str) -> str:
    out = text
    for ch in _ESCAPE_CHARS:
        out = out.replace(ch, "\\" + ch)
    return out


def _wrap(text: str, width: int = 18, max_lines: int = 3) -> str:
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
    if len(lines) > max_lines:
        lines = lines[:max_lines]
    return "\n".join(lines)


class AssetProvider(ABC):
    """Generates a still image (and, optionally, video) from a prompt."""

    name: str = ""
    kind: str = "image"

    @property
    @abstractmethod
    def available(self) -> bool:
        """True when the provider can actually generate assets."""

    @abstractmethod
    async def generate_image(
        self,
        prompt: str,
        output_path: Path | str,
        *,
        width: int = 1080,
        height: int = 1920,
    ) -> Path:
        """Render an image for *prompt* to *output_path*."""


class TitleCardProvider(AssetProvider):
    """Local still generator: a solid gradient card with the scene title."""

    name = "title-card"

    def __init__(self, client: FFmpegClient) -> None:
        self.client = client

    @property
    def available(self) -> bool:
        return self.client.available

    async def generate_image(
        self,
        prompt: str,
        output_path: Path | str,
        *,
        width: int = 1080,
        height: int = 1920,
        background: str = "0x0F172A",
        accent: str = "0x1E3A8A",
        text_color: str = "white",
    ) -> Path:
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        font_size = max(28, min(84, int(width / max(8, len(prompt)) * 1.6) or 56))
        label = _drawtext_escape(_wrap(prompt))
        gradient = (
            f"gradients=s={width}x{height}:c0={background}:c1={accent}:x0=0:y0=0:"
            f"x1={width}:y1={height}:d=1"
        )
        drawtext = (
            f"drawtext{_font_option()}=text='{label}':fontcolor={text_color}:"
            f"fontsize={font_size}:x=(w-text_w)/2:y=(h-text_h)/2:line_spacing=12"
        )
        args = [
            "-y",
            "-f",
            "lavfi",
            "-i",
            gradient,
            "-frames:v",
            "1",
            "-vf",
            drawtext,
            str(target),
        ]
        result = await self.client.run(args, timeout=60.0)
        if not result.ok:
            # Fall back to a plain card (no text) so the pipeline still runs.
            fallback = [
                "-y",
                "-f",
                "lavfi",
                "-i",
                gradient,
                "-frames:v",
                "1",
                str(target),
            ]
            result = await self.client.run(fallback, timeout=60.0)
            if not result.ok:
                raise AssetGenerationError(
                    f"Title-card generation failed: {result.error}\n{result.tail(600)}"
                )
        return target


class StickFigureProvider(AssetProvider):
    """Local still generator drawing a simple stick figure plus a caption.

    Composed entirely from FFmpeg primitives (``color`` + ``drawbox`` +
    ``drawtext``), so it needs no drawing library. Used by the ``stick-figure``
    video capability as a lightweight, always-available visual style.
    """

    name = "stick-figure"

    def __init__(self, client: FFmpegClient) -> None:
        self.client = client

    @property
    def available(self) -> bool:
        return self.client.available

    async def generate_image(
        self,
        prompt: str,
        output_path: Path | str,
        *,
        width: int = 1080,
        height: int = 1920,
        background: str = "0x0B1220",
        ink: str = "0xF8FAFC",
    ) -> Path:
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        cx = width // 2
        limb = max(6, width // 150)
        head = max(18, width // 16)
        top = int(height * 0.28)
        neck = top + head * 2
        body_h = int(height * 0.20)
        arm_y = neck + int(body_h * 0.12)
        arm_len = int(width * 0.16)
        leg_top = neck + body_h
        leg_h = int(height * 0.18)
        caption = _drawtext_escape(_wrap(prompt, width=24, max_lines=3))
        caption_size = max(26, width // 26)
        filters = [
            f"drawtext{_font_option()}=text='o':fontcolor={ink}:fontsize={head * 2}:"
            f"x={cx}-text_w/2:y={top}",
            f"drawbox=x={cx - limb // 2}:y={neck}:w={limb}:h={body_h}:color={ink}:t=fill",
            f"drawbox=x={cx - arm_len}:y={arm_y}:w={arm_len * 2}:h={limb}:color={ink}:t=fill",
            f"drawbox=x={cx - arm_len // 2 - limb // 2}:y={leg_top}:w={limb}:h={leg_h}:"
            f"color={ink}:t=fill",
            f"drawbox=x={cx + arm_len // 2 - limb // 2}:y={leg_top}:w={limb}:h={leg_h}:"
            f"color={ink}:t=fill",
            f"drawtext{_font_option()}=text='{caption}':fontcolor={ink}:fontsize={caption_size}:"
            f"x=(w-text_w)/2:y=h*0.78:line_spacing=10",
        ]
        vf = ",".join(filters)
        args = [
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"color=c={background}:s={width}x{height}:d=1",
            "-frames:v",
            "1",
            "-vf",
            vf,
            str(target),
        ]
        result = await self.client.run(args, timeout=60.0)
        if not result.ok:
            # Fall back to a plain coloured card so the pipeline still runs.
            fallback = [
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"color=c={background}:s={width}x{height}:d=1",
                "-frames:v",
                "1",
                str(target),
            ]
            result = await self.client.run(fallback, timeout=60.0)
            if not result.ok:
                raise AssetGenerationError(
                    f"Stick-figure generation failed: {result.error}\n{result.tail(600)}"
                )
        return target


class ComfyUIProvider(AssetProvider):
    """Interface to a configured ComfyUI/compatible image-generation endpoint."""

    name = "comfyui"

    def __init__(self, base_url: str = "", *, timeout: float = 120.0) -> None:
        self.base_url = base_url.strip().rstrip("/")
        self.timeout = timeout

    @property
    def available(self) -> bool:
        return bool(self.base_url)

    async def generate_image(
        self,
        prompt: str,
        output_path: Path | str,
        *,
        width: int = 1080,
        height: int = 1920,
    ) -> Path:
        if not self.available:
            raise AssetGenerationError(
                "No image-generation service is configured. Set NEXUS_COMFYUI_URL "
                "(or register another asset provider) to enable generated imagery."
            )
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            response = await client.post(
                f"{self.base_url}/prompt",
                json={"prompt": prompt, "width": width, "height": height},
            )
            response.raise_for_status()
            payload = response.json()
        target.write_bytes(json.dumps(payload).encode("utf-8"))
        return target


class AssetManager:
    """Selects an asset provider (defaulting to the local title-card generator)."""

    def __init__(
        self,
        providers: list[AssetProvider] | None = None,
        *,
        default: str | None = None,
    ) -> None:
        self._providers: dict[str, AssetProvider] = {}
        self._default = default
        for provider in providers or []:
            self.register(provider)

    def register(self, provider: AssetProvider) -> None:
        if not provider.name:
            raise ValueError("Asset provider must define a non-empty name.")
        self._providers[provider.name] = provider
        if self._default is None:
            self._default = provider.name

    def set_default(self, name: str) -> None:
        if name not in self._providers:
            raise KeyError(f"Unknown asset provider '{name}'.")
        self._default = name

    @property
    def default_provider(self) -> str | None:
        return self._default

    def get(self, name: str | None = None) -> AssetProvider:
        key = name or self._default
        if key is None or key not in self._providers:
            raise AssetGenerationError("No asset-generation provider is configured.")
        return self._providers[key]

    def has(self, name: str) -> bool:
        return name in self._providers

    def list_providers(self) -> list[dict[str, object]]:
        return [
            {"name": p.name, "available": p.available, "default": p.name == self._default}
            for p in self._providers.values()
        ]
