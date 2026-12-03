"""Phase 7: prompt composition and the local generation workflows."""

from __future__ import annotations

import asyncio

import pytest
from PIL import Image

from core.images import (
    GenerationRequest,
    ImageProviderManager,
    LocalCanvasProvider,
    batch_generate,
    build_prompt,
    default_output_name,
    generate_image,
    generate_variations,
    get_capability,
    inpaint,
    opencv_available,
    outpaint,
)
from core.images.errors import ImageGenerationError, ImageProcessingError


@pytest.fixture
def manager() -> ImageProviderManager:
    return ImageProviderManager([LocalCanvasProvider()])


def test_build_prompt_merges_fragments() -> None:
    request = build_prompt("a cat", style="watercolour", extra="soft light")
    assert request.prompt.startswith("a cat")
    assert "watercolour" in request.prompt and "soft light" in request.prompt
    assert (request.width, request.height) == (1024, 1024)


def test_build_prompt_uses_capability_defaults() -> None:
    request = build_prompt("a poster", capability=get_capability("poster"))
    assert (request.width, request.height) == (1080, 1620)
    assert "poster" in request.prompt.lower()


def test_local_provider_generates(manager, tmp_path) -> None:
    out = tmp_path / "gen.png"
    result = asyncio.run(
        generate_image(
            manager, out, request=GenerationRequest(prompt="hello", width=64, height=48)
        )
    )
    assert result.provider == "local-canvas"
    assert Image.open(out).size == (64, 48)


def test_manager_lists_and_selects(manager) -> None:
    assert manager.default_provider == "local-canvas"
    assert manager.has("local-canvas")
    assert manager.list_providers()[0]["default"] is True


def test_manager_has_no_provider_raises() -> None:
    with pytest.raises(ImageGenerationError):
        ImageProviderManager([]).get()


def test_default_output_name() -> None:
    name = default_output_name("gen")
    assert name.startswith("gen-") and name.endswith(".png")


def test_batch_generate(manager, tmp_path) -> None:
    result = asyncio.run(
        batch_generate(manager, tmp_path / "batch", ["one", "two", "three"], width=32, height=32)
    )
    assert result.count == 3
    assert not result.failures


def test_generate_variations(manager, tmp_path) -> None:
    result = asyncio.run(
        generate_variations(manager, tmp_path / "vars", "same prompt", count=2, width=32, height=32)
    )
    assert result.count == 2


def test_generate_variations_rejects_zero(manager, tmp_path) -> None:
    with pytest.raises(ImageProcessingError):
        asyncio.run(generate_variations(manager, tmp_path / "v", "x", count=0))


@pytest.mark.skipif(not opencv_available(), reason="OpenCV not installed")
def test_inpaint_box(engine, tmp_path, sample_image) -> None:
    out = tmp_path / "inpaint.png"
    inpaint(engine, sample_image, None, out, box=(40, 40, 50, 50))
    assert out.exists()


@pytest.mark.skipif(not opencv_available(), reason="OpenCV not installed")
def test_outpaint_grows_canvas(engine, tmp_path, sample_image) -> None:
    out = tmp_path / "out.png"
    outpaint(engine, sample_image, out, extend=32)
    assert Image.open(out).size == (256 + 64, 192 + 64)


def test_outpaint_unknown_mode(engine, tmp_path, sample_image) -> None:
    if not opencv_available():
        pytest.skip("OpenCV not installed")
    with pytest.raises(ImageProcessingError):
        outpaint(engine, sample_image, tmp_path / "x.png", mode="stretch")
