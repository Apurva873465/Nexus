"""Phase 7: the image tools and their registration in the tool registry."""

from __future__ import annotations

import asyncio

import pytest
from PIL import Image

from core.images import opencv_available
from core.tools import build_registry
from core.tools.base import ToolContext
from core.tools.errors import ToolExecutionError, ToolValidationError
from core.tools.images import (
    IMAGE_TOOLS,
    BatchConvertImagesTool,
    BatchGenerateImagesTool,
    ConvertImageTool,
    CreateThumbnailTool,
    CropImageTool,
    EnhanceImageTool,
    FlipImageTool,
    GenerateImageTool,
    GenerateImageVariationsTool,
    ImageStatusTool,
    InpaintImageTool,
    InspectImageTool,
    ListImageCapabilitiesTool,
    ListImageProfilesTool,
    OutpaintImageTool,
    RemoveBackgroundTool,
    ResizeImageTool,
    RotateImageTool,
)


# -- registration ----------------------------------------------------------
def test_image_tools_registered() -> None:
    registry = build_registry()
    image = registry.by_category("image")
    assert len(image) == len(IMAGE_TOOLS) == 18
    assert {"generate_image", "remove_background", "inspect_image"} <= set(image)


def test_image_tools_carry_run_timeout() -> None:
    registry = build_registry()
    assert registry.get("generate_image").run_timeout == 600.0
    assert registry.get("batch_generate_images").run_timeout == 900.0
    assert registry.get("image_status").category == "image"


# -- status / catalog ------------------------------------------------------
def test_image_status_tool(image_context) -> None:
    result = asyncio.run(ImageStatusTool().run({}, image_context))
    assert result.ok
    assert result.data["available"] is True
    assert len(result.data["profiles"]) == 15


def test_list_image_profiles_tool(image_context) -> None:
    result = asyncio.run(ListImageProfilesTool().run({}, image_context))
    assert result.ok
    assert len(result.data["profiles"]) == 15


def test_list_image_capabilities_filter(image_context) -> None:
    result = asyncio.run(ListImageCapabilitiesTool().run({"kind": "edit"}, image_context))
    assert result.ok
    assert result.data["capabilities"]
    assert all(c["kind"] == "edit" for c in result.data["capabilities"])


def test_inspect_image_tool(image_context, sample_image) -> None:
    result = asyncio.run(InspectImageTool().run({"path": "sample.png"}, image_context))
    assert result.ok
    assert result.data["width"] == 256 and result.data["height"] == 192


# -- edits -----------------------------------------------------------------
def test_resize_image_tool(image_context, sample_image) -> None:
    result = asyncio.run(
        ResizeImageTool().run(
            {"input": "sample.png", "output": "small.png", "width": 64}, image_context
        )
    )
    assert result.ok
    assert Image.open(image_context.workspace_root / "small.png").size == (64, 48)


def test_crop_image_tool(image_context, sample_image) -> None:
    result = asyncio.run(
        CropImageTool().run(
            {"input": "sample.png", "output": "c.png", "x": 0, "y": 0, "width": 40, "height": 40},
            image_context,
        )
    )
    assert result.ok
    assert Image.open(image_context.workspace_root / "c.png").size == (40, 40)


def test_rotate_image_tool(image_context, sample_image) -> None:
    result = asyncio.run(
        RotateImageTool().run(
            {"input": "sample.png", "output": "rot.png", "degrees": 90}, image_context
        )
    )
    assert result.ok
    assert Image.open(image_context.workspace_root / "rot.png").size == (192, 256)


def test_flip_image_tool(image_context, sample_image) -> None:
    result = asyncio.run(
        FlipImageTool().run(
            {"input": "sample.png", "output": "f.png", "direction": "horizontal"}, image_context
        )
    )
    assert result.ok


def test_convert_image_tool_with_profile(image_context, sample_image) -> None:
    result = asyncio.run(
        ConvertImageTool().run(
            {"input": "sample.png", "output": "thumb.jpg", "profile": "youtube_thumbnail"},
            image_context,
        )
    )
    assert result.ok
    assert Image.open(image_context.workspace_root / "thumb.jpg").size == (1280, 720)


def test_convert_image_tool_unknown_profile(image_context, sample_image) -> None:
    with pytest.raises(ToolValidationError):
        asyncio.run(
            ConvertImageTool().run(
                {"input": "sample.png", "output": "x.png", "profile": "ghost"}, image_context
            )
        )


def test_enhance_image_tool_requires_adjustment(image_context, sample_image) -> None:
    with pytest.raises(ToolValidationError):
        asyncio.run(EnhanceImageTool().run({"input": "sample.png"}, image_context))


def test_enhance_image_tool(image_context, sample_image) -> None:
    result = asyncio.run(
        EnhanceImageTool().run(
            {"input": "sample.png", "output": "e.png", "brightness": 1.2}, image_context
        )
    )
    assert result.ok


def test_create_thumbnail_tool(image_context, sample_image) -> None:
    result = asyncio.run(
        CreateThumbnailTool().run(
            {"input": "sample.png", "output": "t.jpg", "width": 64, "height": 64}, image_context
        )
    )
    assert result.ok
    assert Image.open(image_context.workspace_root / "t.jpg").size == (64, 64)


def test_remove_background_tool_chroma(image_context, tmp_path) -> None:
    Image.new("RGB", (48, 48), (0, 180, 0)).save(tmp_path / "solid.png")
    result = asyncio.run(
        RemoveBackgroundTool().run(
            {"input": "solid.png", "output": "cut.png", "method": "chroma"}, image_context
        )
    )
    assert result.ok
    assert Image.open(tmp_path / "cut.png").mode == "RGBA"


# -- generation ------------------------------------------------------------
def test_generate_image_tool(image_context) -> None:
    result = asyncio.run(
        GenerateImageTool().run(
            {"prompt": "a blue circle", "output": "gen.png", "width": 64, "height": 64},
            image_context,
        )
    )
    assert result.ok
    assert result.data["provider"] == "local-canvas"


def test_batch_generate_tool(image_context) -> None:
    result = asyncio.run(
        BatchGenerateImagesTool().run(
            {"prompts": ["one", "two"], "width": 32, "height": 32}, image_context
        )
    )
    assert result.ok
    assert len(result.data["produced"]) == 2


def test_batch_generate_tool_requires_prompts(image_context) -> None:
    with pytest.raises(ToolValidationError):
        asyncio.run(BatchGenerateImagesTool().run({"prompts": ["  "]}, image_context))


def test_generate_variations_tool(image_context) -> None:
    result = asyncio.run(
        GenerateImageVariationsTool().run(
            {"prompt": "pattern", "count": 2, "width": 32, "height": 32}, image_context
        )
    )
    assert result.ok
    assert len(result.data["produced"]) == 2


def test_batch_convert_tool(image_context, tmp_path, sample_image) -> None:
    Image.new("RGB", (20, 20), (1, 2, 3)).save(tmp_path / "b.png")
    result = asyncio.run(
        BatchConvertImagesTool().run({"inputs": ["sample.png", "b.png"], "format": "webp"}, image_context)
    )
    assert result.ok
    assert len(result.data["produced"]) == 2


@pytest.mark.skipif(not opencv_available(), reason="OpenCV not installed")
def test_inpaint_tool(image_context, sample_image) -> None:
    result = asyncio.run(
        InpaintImageTool().run(
            {"input": "sample.png", "output": "ip.png", "x": 10, "y": 10, "width": 20, "height": 20},
            image_context,
        )
    )
    assert result.ok


@pytest.mark.skipif(not opencv_available(), reason="OpenCV not installed")
def test_outpaint_tool(image_context, sample_image) -> None:
    result = asyncio.run(
        OutpaintImageTool().run(
            {"input": "sample.png", "output": "op.png", "extend": 16}, image_context
        )
    )
    assert result.ok
    assert result.data["width"] == 256 + 32


# -- guardrails ------------------------------------------------------------
def test_image_tool_blocks_escape(image_context) -> None:
    with pytest.raises(ToolExecutionError):
        asyncio.run(InspectImageTool().run({"path": "../../secret.png"}, image_context))


def test_image_tool_without_studio_raises(tmp_path) -> None:
    context = ToolContext(workspace_root=tmp_path, metadata={})
    with pytest.raises(ToolExecutionError):
        asyncio.run(ImageStatusTool().run({}, context))
