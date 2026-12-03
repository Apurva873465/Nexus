"""Shared fixtures for the media studio tests (Phase 6).

FFmpeg is required for the engine/operation/assembler tests. Each such module
declares its own ``pytestmark`` skip (see the modules) so those tests are
skipped — not failed — on a machine without FFmpeg installed.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from core.execution.runtime import ToolRuntime
from core.media import FFmpegClient, MediaStudio
from core.tools.base import ToolContext


def make_clip(
    client: FFmpegClient,
    path: Path,
    *,
    duration: float = 2.0,
    size: str = "320x240",
    rate: int = 30,
    audio: bool = True,
) -> Path:
    """Render a tiny test clip (testsrc + sine) to *path* synchronously."""
    path.parent.mkdir(parents=True, exist_ok=True)
    args = [
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=size={size}:rate={rate}:duration={duration}",
    ]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={duration}"]
    args += ["-c:v", "libx264", "-pix_fmt", "yuv420p"]
    if audio:
        args += ["-c:a", "aac", "-shortest"]
    args.append(str(path))
    result = asyncio.run(client.run(args, timeout=180.0))
    if not result.ok:
        raise RuntimeError(f"Failed to create test clip: {result.tail()}")
    return path


def make_audio(client: FFmpegClient, path: Path, *, duration: float = 2.0) -> Path:
    """Render a tiny audio-only file to *path* synchronously."""
    path.parent.mkdir(parents=True, exist_ok=True)
    args = [
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=330:duration={duration}",
        "-c:a",
        "libmp3lame",
        str(path),
    ]
    result = asyncio.run(client.run(args, timeout=120.0))
    if not result.ok:
        raise RuntimeError(f"Failed to create test audio: {result.tail()}")
    return path


@pytest.fixture
def client() -> FFmpegClient:
    return FFmpegClient()


@pytest.fixture
def studio(tmp_path: Path) -> MediaStudio:
    return MediaStudio.create(tmp_path)


@pytest.fixture
def media_context(tmp_path: Path, studio: MediaStudio) -> ToolContext:
    runtime = ToolRuntime(media=studio)
    return ToolContext(
        workspace_root=tmp_path, run_id="media-test", metadata={"runtime": runtime}
    )


@pytest.fixture
def clip_factory(client: FFmpegClient):
    def _make(path: Path, **kwargs) -> Path:
        return make_clip(client, Path(path), **kwargs)

    return _make


@pytest.fixture
def audio_factory(client: FFmpegClient):
    def _make(path: Path, **kwargs) -> Path:
        return make_audio(client, Path(path), **kwargs)

    return _make


@pytest.fixture
def sample_video(clip_factory, tmp_path: Path) -> Path:
    return clip_factory(tmp_path / "sample.mp4")


@pytest.fixture
def sample_audio(audio_factory, tmp_path: Path) -> Path:
    return audio_factory(tmp_path / "music.mp3")
