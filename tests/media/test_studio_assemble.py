"""Phase 6: the media studio bundle and automated video assembly."""

from __future__ import annotations

import asyncio

import pytest

from core.media import FFmpegClient, MediaStudio, ScenePlan, Storyboard, probe

requires_ffmpeg = pytest.mark.skipif(
    not FFmpegClient().available, reason="FFmpeg/ffprobe are not available on this machine."
)


def test_studio_status_and_availability(tmp_path) -> None:
    studio = MediaStudio.create(tmp_path)
    status = studio.status()
    assert set(status) >= {"available", "ffmpeg", "font", "profiles", "capabilities", "tts", "assets", "renders"}
    assert len(status["profiles"]) == 8
    assert len(status["capabilities"]) == 11
    assert studio.outputs_dir.exists()
    asyncio.run(studio.close())


def test_studio_with_comfyui_url(tmp_path) -> None:
    studio = MediaStudio.create(tmp_path, comfyui_url="http://localhost:8188")
    assert studio.assets.default_provider == "comfyui"
    assert studio.assets.has("comfyui") is True


@requires_ffmpeg
def test_studio_available_with_ffmpeg(tmp_path) -> None:
    studio = MediaStudio.create(tmp_path)
    assert studio.available is True


def _storyboard() -> Storyboard:
    return Storyboard(
        title="Demo",
        script="Scene one narration. Scene two narration.",
        scenes=[
            ScenePlan(index=0, narration="Scene one narration.", visual_prompt="Scene one", duration=1.5),
            ScenePlan(index=1, narration="Scene two narration.", visual_prompt="Scene two", duration=1.5),
        ],
    )


@requires_ffmpeg
def test_assemble_video_with_generated_visuals(client, tmp_path) -> None:
    studio = MediaStudio.create(tmp_path)
    work = tmp_path / "work"
    out = tmp_path / "final.mp4"
    result = asyncio.run(
        studio.assembler.build(
            _storyboard(),
            output_path=out,
            work_dir=work,
            profile="preview_480p",
            burn_captions=False,
            generate_visuals=True,
        )
    )
    assert result.ok is True
    assert out.exists()
    info = asyncio.run(probe(client, out))
    assert info.resolution == (854, 480)
    assert info.duration is not None and info.duration > 1.5
    asyncio.run(studio.close())


@requires_ffmpeg
def test_assemble_video_burns_captions(client, tmp_path) -> None:
    studio = MediaStudio.create(tmp_path)
    out = tmp_path / "captioned.mp4"
    result = asyncio.run(
        studio.assembler.build(
            _storyboard(),
            output_path=out,
            work_dir=tmp_path / "work2",
            profile="preview_480p",
            burn_captions=True,
            generate_visuals=True,
        )
    )
    assert result.ok is True
    assert any("burned captions" in stage for stage in result.stages)
    assert (tmp_path / "work2" / "captions.srt").exists()
    asyncio.run(studio.close())


@requires_ffmpeg
def test_assemble_empty_storyboard_raises(tmp_path) -> None:
    studio = MediaStudio.create(tmp_path)
    empty = Storyboard(title="Empty", script="", scenes=[])
    with pytest.raises(ValueError):
        asyncio.run(
            studio.assembler.build(empty, output_path=tmp_path / "x.mp4", work_dir=tmp_path / "w")
        )


@requires_ffmpeg
def test_assemble_single_scene_storyboard(client, tmp_path) -> None:
    studio = MediaStudio.create(tmp_path)
    single = Storyboard(
        title="One",
        script="Only one scene here.",
        scenes=[
            ScenePlan(index=0, narration="Only one scene here.", visual_prompt="One", duration=1.5)
        ],
    )
    out = tmp_path / "single.mp4"
    result = asyncio.run(
        studio.assembler.build(
            single,
            output_path=out,
            work_dir=tmp_path / "work1",
            profile="preview_480p",
            burn_captions=False,
            generate_visuals=True,
        )
    )
    assert result.ok is True
    assert result.scenes == 1
    assert "single scene" in result.stages
    assert out.exists()
    info = asyncio.run(probe(client, out))
    assert info.resolution == (854, 480)
    assert info.duration is not None and info.duration > 0
    asyncio.run(studio.close())
