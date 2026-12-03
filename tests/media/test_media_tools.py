"""Phase 6: the media tools and their registration in the tool registry."""

from __future__ import annotations

import asyncio

import pytest

from core.media import FFmpegClient
from core.tools import build_registry
from core.tools.base import ToolContext
from core.tools.errors import ToolExecutionError
from core.tools.media import (
    CreateStoryboardTool,
    GenerateSubtitlesTool,
    InspectMediaTool,
    ListExportProfilesTool,
    ListVideoCapabilitiesTool,
    MEDIA_TOOLS,
    MediaStatusTool,
)

requires_ffmpeg = pytest.mark.skipif(
    not FFmpegClient().available, reason="FFmpeg/ffprobe are not available on this machine."
)


def test_media_tools_registered() -> None:
    registry = build_registry()
    media = registry.by_category("media")
    assert len(media) == len(MEDIA_TOOLS) == 26
    assert {"inspect_media", "trim_video", "assemble_video", "export_video"} <= set(media)


def test_media_tools_carry_run_timeout() -> None:
    registry = build_registry()
    assert registry.get("merge_videos").run_timeout == 900.0
    assert registry.get("assemble_video").run_timeout == 1800.0
    assert registry.get("media_status").category == "media"


@requires_ffmpeg
def test_media_status_tool(media_context) -> None:
    result = asyncio.run(MediaStatusTool().run({}, media_context))
    assert result.ok
    assert result.data["available"] is True
    assert len(result.data["profiles"]) == 8


def test_list_export_profiles_tool(media_context) -> None:
    result = asyncio.run(ListExportProfilesTool().run({}, media_context))
    assert result.ok
    assert len(result.data["profiles"]) == 8
    assert result.data["profiles"][0]["name"]


def test_list_video_capabilities_tool_filters(media_context) -> None:
    result = asyncio.run(ListVideoCapabilitiesTool().run({"kind": "create"}, media_context))
    assert result.ok
    assert result.data["capabilities"]
    assert all(c["kind"] == "create" for c in result.data["capabilities"])


@requires_ffmpeg
def test_inspect_media_tool(media_context, sample_video) -> None:
    result = asyncio.run(InspectMediaTool().run({"path": "sample.mp4"}, media_context))
    assert result.ok
    assert result.data["kind"] == "video"
    assert result.data["streams"]


@requires_ffmpeg
def test_inspect_media_tool_blocks_escape(media_context) -> None:
    with pytest.raises(ToolExecutionError):
        asyncio.run(InspectMediaTool().run({"path": "../../secret.mp4"}, media_context))


@requires_ffmpeg
def test_generate_subtitles_tool(media_context, tmp_path) -> None:
    result = asyncio.run(
        GenerateSubtitlesTool().run(
            {"text": "Hello there. Second cue.", "output": "captions.srt", "total_duration": 8.0},
            media_context,
        )
    )
    assert result.ok
    assert (tmp_path / "captions.srt").exists()


def test_create_storyboard_tool(media_context, tmp_path) -> None:
    result = asyncio.run(
        CreateStoryboardTool().run(
            {"title": "My Clip", "script": "First beat. Second beat.", "output": "board.json"},
            media_context,
        )
    )
    assert result.ok
    assert (tmp_path / "board.json").exists()
    assert result.data["storyboard"]["title"] == "My Clip"


def test_media_tool_without_studio_raises(tmp_path) -> None:
    context = ToolContext(workspace_root=tmp_path, metadata={})
    with pytest.raises(ToolExecutionError):
        asyncio.run(MediaStatusTool().run({}, context))


@requires_ffmpeg
def test_assemble_video_tool_single_scene(media_context) -> None:
    # A single-scene storyboard must assemble without calling merge(), and the
    # result path (a str) must format correctly through _relative().
    from pathlib import Path

    from core.tools.media import AssembleVideoTool

    media_context.metadata["runtime"].media.assembler.tts = None  # keep the test offline
    result = asyncio.run(
        AssembleVideoTool().run(
            {
                "title": "One Scene",
                "script": "Only one line of narration.",
                "output": "outputs/videos/one.mp4",
            },
            media_context,
        )
    )
    assert result.ok is True
    assert result.data["scenes"] == 1
    assert "single scene" in result.data["stages"]
    assert (Path(media_context.workspace_root) / "outputs" / "videos" / "one.mp4").exists()
