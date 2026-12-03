"""Phase 6: TTS providers and asset-generation providers."""

from __future__ import annotations

import asyncio

import pytest

from core.media import (
    AssetManager,
    ComfyUIProvider,
    EdgeTTSProvider,
    FFmpegClient,
    StickFigureProvider,
    TitleCardProvider,
    TTSManager,
    TTSUnavailableError,
)
from core.media.errors import AssetGenerationError
from core.media.schemas import TTSResult, Voice

requires_ffmpeg = pytest.mark.skipif(
    not FFmpegClient().available, reason="FFmpeg/ffprobe are not available on this machine."
)


# -- TTS -------------------------------------------------------------------
def test_tts_manager_registration_and_default() -> None:
    manager = TTSManager([EdgeTTSProvider()])
    assert manager.default_provider == "edge"
    assert manager.list_providers()[0]["name"] == "edge"
    assert isinstance(manager.get().available, bool)
    assert manager.get("edge") is manager.get()


def test_tts_manager_unknown_provider() -> None:
    manager = TTSManager([EdgeTTSProvider()])
    with pytest.raises(TTSUnavailableError):
        manager.get("ghost")
    with pytest.raises(KeyError):
        manager.set_default("ghost")


def test_tts_manager_synthesize_or_unavailable(tmp_path) -> None:
    manager = TTSManager([EdgeTTSProvider()])
    provider = manager.get()
    if provider.available:
        pytest.skip("edge-tts installed; live synthesis is exercised manually")
    with pytest.raises(TTSUnavailableError):
        asyncio.run(manager.synthesize("hello", tmp_path / "v.mp3"))


def test_tts_manager_accepts_custom_provider(tmp_path) -> None:
    class FakeProvider(EdgeTTSProvider):
        name = "fake"

        @property
        def available(self) -> bool:
            return True

        async def list_voices(self) -> list[Voice]:
            return [Voice(id="v1", label="Voice One", language="en-US", gender="Female")]

        async def synthesize(self, text, output_path, *, voice=None, rate="+0%", volume="+0%") -> TTSResult:
            return TTSResult(path=str(output_path), provider=self.name, voice=voice or "v1")

    manager = TTSManager([FakeProvider()])
    assert manager.available_providers() == ["fake"]
    voices = asyncio.run(manager.get().list_voices())
    assert voices[0].id == "v1"
    result = asyncio.run(manager.synthesize("hi", tmp_path / "a.mp3"))
    assert result.provider == "fake"


# -- asset providers -------------------------------------------------------
def test_asset_manager_default_and_lookup(client) -> None:
    manager = AssetManager([TitleCardProvider(client), StickFigureProvider(client)])
    assert manager.default_provider == "title-card"
    assert manager.has("stick-figure") is True
    assert manager.has("comfyui") is False
    assert {p["name"] for p in manager.list_providers()} == {"title-card", "stick-figure"}
    with pytest.raises(AssetGenerationError):
        AssetManager().get()


def test_comfyui_provider_requires_configuration(tmp_path) -> None:
    provider = ComfyUIProvider("")
    assert provider.available is False
    with pytest.raises(AssetGenerationError):
        asyncio.run(provider.generate_image("a cat", tmp_path / "a.png"))
    assert ComfyUIProvider("http://localhost:8188").available is True


@requires_ffmpeg
def test_title_card_generates_png(client, tmp_path) -> None:
    provider = TitleCardProvider(client)
    assert provider.available is True
    out = asyncio.run(provider.generate_image("Hello Nexus", tmp_path / "card.png", width=320, height=240))
    assert out.exists() and out.stat().st_size > 0


@requires_ffmpeg
def test_stick_figure_generates_png(client, tmp_path) -> None:
    provider = StickFigureProvider(client)
    out = asyncio.run(provider.generate_image("A simple scene", tmp_path / "stick.png", width=320, height=480))
    assert out.exists() and out.stat().st_size > 0
