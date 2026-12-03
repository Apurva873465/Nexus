"""Shared fixtures for the image studio tests (Phase 7).

Pillow is a hard dependency of the image studio, so these fixtures always
work. OpenCV and Numpy are optional; the tests that need them declare their own
``pytest.mark.skipif`` guards (see the modules), mirroring the media studio's
FFmpeg handling.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from core.execution.runtime import ToolRuntime
from core.images import ImageEngine, ImageStudio
from core.tools.base import ToolContext


def make_image(
    path: Path,
    *,
    size: tuple[int, int] = (256, 192),
    mode: str = "RGB",
    colour: tuple[int, ...] = (40, 90, 200),
    box: bool = True,
) -> Path:
    """Write a small test image (a solid field with a light inner square)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new(mode, size, colour)
    if box and mode not in {"L", "1"}:
        draw = ImageDraw.Draw(image)
        draw.rectangle(
            [size[0] // 4, size[1] // 4, size[0] * 3 // 4, size[1] * 3 // 4],
            fill=(240, 240, 240),
        )
    image.save(path)
    return path


@pytest.fixture
def engine() -> ImageEngine:
    return ImageEngine()


@pytest.fixture
def studio(tmp_path: Path) -> ImageStudio:
    return ImageStudio.create(tmp_path)


@pytest.fixture
def image_context(tmp_path: Path, studio: ImageStudio) -> ToolContext:
    runtime = ToolRuntime(images=studio)
    return ToolContext(workspace_root=tmp_path, run_id="image-test", metadata={"runtime": runtime})


@pytest.fixture
def image_factory():
    def _make(path: Path, **kwargs) -> Path:
        return make_image(Path(path), **kwargs)

    return _make


@pytest.fixture
def sample_image(image_factory, tmp_path: Path) -> Path:
    return image_factory(tmp_path / "sample.png")
