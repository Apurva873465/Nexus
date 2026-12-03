"""Phase 7: local image editing operations."""

from __future__ import annotations

import asyncio

import pytest
from PIL import Image

from core.images import ImageAdjustments, ImageEditor, opencv_available
from core.images.errors import ImageProcessingError


@pytest.fixture
def editor(engine, tmp_path) -> ImageEditor:
    return ImageEditor(engine, outputs_dir=tmp_path / "out")


def test_resize_exact(editor, tmp_path, sample_image) -> None:
    out = tmp_path / "r.png"
    asyncio.run(editor.resize(sample_image, out, width=100, height=50, fit="stretch"))
    assert Image.open(out).size == (100, 50)


def test_resize_aspect_single_axis(editor, tmp_path, sample_image) -> None:
    out = tmp_path / "r.png"
    asyncio.run(editor.resize(sample_image, out, width=128))
    assert Image.open(out).size == (128, 96)


def test_resize_contain_pads(editor, tmp_path, sample_image) -> None:
    out = tmp_path / "r.png"
    asyncio.run(editor.resize(sample_image, out, width=200, height=200, fit="contain"))
    assert Image.open(out).size == (200, 200)


def test_resize_requires_a_size(editor, tmp_path, sample_image) -> None:
    with pytest.raises(ImageProcessingError):
        asyncio.run(editor.resize(sample_image, tmp_path / "x.png"))


def test_crop(editor, tmp_path, sample_image) -> None:
    out = tmp_path / "c.png"
    asyncio.run(editor.crop(sample_image, out, x=10, y=10, width=64, height=48))
    assert Image.open(out).size == (64, 48)


def test_crop_out_of_bounds(editor, tmp_path, sample_image) -> None:
    with pytest.raises(ImageProcessingError):
        asyncio.run(
            editor.crop(sample_image, tmp_path / "x.png", x=0, y=0, width=999, height=999)
        )


def test_rotate_expand(editor, tmp_path, sample_image) -> None:
    out = tmp_path / "rot.png"
    asyncio.run(editor.rotate(sample_image, out, degrees=90, expand=True))
    assert Image.open(out).size == (192, 256)


def test_flip_vertical(editor, tmp_path, sample_image) -> None:
    out = tmp_path / "f.png"
    asyncio.run(editor.flip(sample_image, out, direction="vertical"))
    assert out.exists()


def test_flip_invalid_direction(editor, tmp_path, sample_image) -> None:
    with pytest.raises(ImageProcessingError):
        asyncio.run(editor.flip(sample_image, tmp_path / "x.png", direction="diagonal"))


def test_convert_max_box(editor, tmp_path, sample_image) -> None:
    out = tmp_path / "conv.jpg"
    asyncio.run(editor.convert(sample_image, out, max_width=100))
    assert Image.open(out).size[0] == 100


def test_convert_target_box_cover(editor, tmp_path, sample_image) -> None:
    out = tmp_path / "conv.png"
    asyncio.run(editor.convert(sample_image, out, target_width=80, target_height=80, fit="cover"))
    assert Image.open(out).size == (80, 80)


def test_enhance_grayscale(editor, tmp_path, sample_image) -> None:
    out = tmp_path / "g.png"
    asyncio.run(editor.enhance(sample_image, out, adjustments=ImageAdjustments(grayscale=True)))
    r, g, b = Image.open(out).convert("RGB").getpixel((5, 5))
    assert abs(r - g) <= 2 and abs(g - b) <= 2


def test_enhance_invert(editor, tmp_path, sample_image) -> None:
    out = tmp_path / "inv.png"
    asyncio.run(editor.enhance(sample_image, out, adjustments={"invert": True}))
    assert out.exists()


def test_create_thumbnail_default(editor, tmp_path, sample_image) -> None:
    out = tmp_path / "thumb.jpg"
    asyncio.run(editor.create_thumbnail(sample_image, out, width=64, height=64))
    assert Image.open(out).size == (64, 64)


def test_remove_background_chroma(editor, tmp_path) -> None:
    src = tmp_path / "solid.png"
    Image.new("RGB", (64, 64), (10, 200, 10)).save(src)
    out = tmp_path / "cut.png"
    asyncio.run(editor.remove_background(src, out, method="chroma"))
    result = Image.open(out)
    assert result.mode == "RGBA"
    assert result.getchannel("A").getextrema()[0] == 0


def test_remove_background_to_jpeg_flattens(editor, tmp_path) -> None:
    src = tmp_path / "solid.png"
    Image.new("RGB", (64, 64), (30, 30, 200)).save(src)
    out = tmp_path / "flat.jpg"
    asyncio.run(editor.remove_background(src, out, method="chroma"))
    assert Image.open(out).mode == "RGB"


@pytest.mark.skipif(not opencv_available(), reason="OpenCV not installed")
def test_remove_background_grabcut(editor, tmp_path, sample_image) -> None:
    out = tmp_path / "grab.png"
    asyncio.run(editor.remove_background(sample_image, out, method="grabcut", iterations=2))
    assert Image.open(out).mode == "RGBA"
