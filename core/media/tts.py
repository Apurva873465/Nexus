"""Text-to-speech providers (Phase 6, Step B).

A small provider interface plus a registry. The bundled `edge-tts` provider
uses Microsoft Edge's online neural voices (no API key); it is imported
lazily so the package stays optional. Additional "configured TTS services"
can be registered by implementing :class:`TTSProvider`.
"""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from pathlib import Path

from .errors import TTSUnavailableError
from .schemas import TTSResult, Voice


class TTSProvider(ABC):
    """Synthesises speech from text."""

    name: str = ""

    @property
    @abstractmethod
    def available(self) -> bool:
        """True when the provider's backend is installed/configured."""

    async def list_voices(self) -> list[Voice]:
        return []

    @abstractmethod
    async def synthesize(
        self,
        text: str,
        output_path: Path | str,
        *,
        voice: str | None = None,
        rate: str = "+0%",
        volume: str = "+0%",
    ) -> TTSResult:
        """Render *text* to an audio file at *output_path*."""


class EdgeTTSProvider(TTSProvider):
    """Online neural TTS using the ``edge-tts`` package (no API key)."""

    name = "edge"
    DEFAULT_VOICE = "en-US-AriaNeural"

    def __init__(self) -> None:
        try:  # lazy optional import
            import edge_tts  # noqa: F401

            self._module = edge_tts
        except Exception:  # noqa: BLE001 - any import failure means unavailable
            self._module = None

    @property
    def available(self) -> bool:
        return self._module is not None

    async def list_voices(self) -> list[Voice]:
        if not self.available:
            return []
        raw = await self._module.list_voices()
        voices: list[Voice] = []
        for item in raw:
            voices.append(
                Voice(
                    id=item.get("ShortName", ""),
                    label=item.get("FriendlyName", item.get("ShortName", "")),
                    language=item.get("Locale", ""),
                    gender=item.get("Gender", ""),
                )
            )
        return sorted(voices, key=lambda v: v.id)

    async def synthesize(
        self,
        text: str,
        output_path: Path | str,
        *,
        voice: str | None = None,
        rate: str = "+0%",
        volume: str = "+0%",
    ) -> TTSResult:
        if not self.available:
            raise TTSUnavailableError(
                "edge-tts is not installed. Run 'pip install edge-tts' to enable it."
            )
        if not text.strip():
            raise TTSUnavailableError("Cannot synthesise empty text.")
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        chosen = voice or self.DEFAULT_VOICE
        communicate = self._module.Communicate(text, chosen, rate=rate, volume=volume)
        await communicate.save(str(target))
        if not target.exists():
            raise TTSUnavailableError("TTS produced no audio file.")
        return TTSResult(path=str(target), provider=self.name, voice=chosen)


class TTSManager:
    """Registry of TTS providers with a selectable default."""

    def __init__(self, providers: list[TTSProvider] | None = None) -> None:
        self._providers: dict[str, TTSProvider] = {}
        self._default: str | None = None
        for provider in providers if providers is not None else [EdgeTTSProvider()]:
            self.register(provider)

    def register(self, provider: TTSProvider) -> None:
        if not provider.name:
            raise ValueError("TTS provider must define a non-empty name.")
        self._providers[provider.name] = provider
        if self._default is None:
            self._default = provider.name

    @property
    def default_provider(self) -> str | None:
        return self._default

    def set_default(self, name: str) -> None:
        if name not in self._providers:
            raise KeyError(f"Unknown TTS provider '{name}'.")
        self._default = name

    def get(self, name: str | None = None) -> TTSProvider:
        key = name or self._default
        if key is None or key not in self._providers:
            raise TTSUnavailableError("No text-to-speech provider is configured.")
        return self._providers[key]

    def list_providers(self) -> list[dict[str, object]]:
        return [
            {"name": p.name, "available": p.available, "default": p.name == self._default}
            for p in self._providers.values()
        ]

    def available_providers(self) -> list[str]:
        return [p.name for p in self._providers.values() if p.available]

    async def synthesize(
        self,
        text: str,
        output_path: Path | str,
        *,
        provider: str | None = None,
        voice: str | None = None,
        rate: str = "+0%",
        volume: str = "+0%",
    ) -> TTSResult:
        return await self.get(provider).synthesize(
            text, output_path, voice=voice, rate=rate, volume=volume
        )

    @staticmethod
    async def gather_voices(provider: TTSProvider) -> list[Voice]:
        return await provider.list_voices()

    async def close(self) -> None:
        # Reserved for providers that hold resources; nothing to do today.
        await asyncio.sleep(0)
