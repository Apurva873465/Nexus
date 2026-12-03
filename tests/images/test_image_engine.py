"""Phase 7: the Pillow image engine — load/save/inspect and colour analysis."""

from __future__ import annotations

import pytest
from PIL import Image

from core.images import (
    ImageFormat,
    UnsupportedImageError,
    format_from_path,
    inspect_image,
    numpy_available,
    opencv_available,
    parse_color,
)
from core.images.errors import ImageInspectionError, ImageProcessingError, ImageProcessingUnavailableError


def test_status_reports_versions(engine) -> None:
    status = engine.status()
    assert status["available"] is True
    assert status["pillow"]
    assert isinstance(status["opencv"], bool)
    assert isinstance(status["numpy"], bool)
    assert "png" in status["formats"]


def test_format_from_path_variants() -> None:
    assert format_from_path("a.PNG") == ImageFormat.PNG
    assert format_from_path("b.jpeg") == ImageFormat.JPEG
    assert format_from_path("c.webp") == ImageFormat.WEBP
    assert format_from_path("d.tiff") == ImageFormat.TIFF


def test_format_from_path_unknown() -> None:
    with pytest.raises(UnsupportedImageError):
        format_from_path("file.xyz")


def test_parse_color_hex_name_and_tuple() -> None:
    assert parse_color("#FF0000") == (255, 0, 0, 255)
    assert parse_color("white") == (255, 255, 255, 255)
    assert parse_color((1, 2, 3), alpha=10) == (1, 2, 3, 10)


def test_parse_color_invalid() -> None:
    with pytest.raises(ImageProcessingError):
        parse_color("not-a-colour")


def test_load_and_save_roundtrip(engine, sample_image, tmp_path) -> None:
    image = engine.load(sample_image)
    assert image.size == (256, 192)
    target = tmp_path / "copy.webp"
    engine.save(image, target)
    assert target.exists()
    assert engine.load(target).size == (256, 192)


def test_save_flattens_alpha_for_jpeg(engine, tmp_path) -> None:
    rgba = Image.new("RGBA", (20, 20), (255, 0, 0, 128))
    target = tmp_path / "flat.jpg"
    engine.save(rgba, target, fmt=ImageFormat.JPEG)
    assert engine.load(target).mode == "RGB"


def test_load_missing_raises(engine, tmp_path) -> None:
    with pytest.raises(ImageInspectionError):
        engine.load(tmp_path / "ghost.png")


def test_inspect_metadata(sample_image) -> None:
    info = inspect_image(sample_image, colors=3)
    assert (info.width, info.height) == (256, 192)
    assert info.format == "PNG"
    assert info.orientation == "landscape"
    assert info.mode == "RGB"
    assert len(info.dominant_colors) == 3
    assert info.dominant_colors[0].hex.startswith("#")
    assert info.size_bytes and info.size_bytes > 0
    assert "256x192" in info.summary()


def test_inspect_portrait_orientation(tmp_path, image_factory) -> None:
    path = image_factory(tmp_path / "tall.png", size=(100, 400))
    info = inspect_image(path)
    assert info.orientation == "portrait"
    assert info.aspect_ratio == 0.25


def test_inspect_alpha_detection(tmp_path) -> None:
    path = tmp_path / "alpha.png"
    Image.new("RGBA", (10, 10), (0, 0, 0, 0)).save(path)
    assert inspect_image(path).has_alpha is True


def test_require_opencv_matches_availability(engine) -> None:
    if opencv_available():
        assert engine.require_opencv("test") is not None
    else:
        with pytest.raises(ImageProcessingUnavailableError):
            engine.require_opencv("test")


@pytest.mark.skipif(not numpy_available(), reason="numpy not installed")
def test_numpy_bridge_roundtrip(engine, sample_image) -> None:
    image = engine.load(sample_image)
    array = engine.to_numpy(image)
    assert array.shape == (192, 256, 3)
    assert engine.from_numpy(array).size == image.size
