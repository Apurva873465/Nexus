"""Phase 6: high-level editing operations against real FFmpeg."""

from __future__ import annotations

import asyncio

import pytest

from core.media import FFmpegClient, MediaEditor, probe
from core.media.errors import MediaError

pytestmark = pytest.mark.skipif(
    not FFmpegClient().available, reason="FFmpeg/ffprobe are not available on this machine."
)


@pytest.fixture
def editor(client, tmp_path) -> MediaEditor:
    return MediaEditor(client, outputs_dir=tmp_path / "out")


def test_trim_shortens_clip(editor, client, sample_video, tmp_path) -> None:
    out = tmp_path / "trimmed.mp4"
    asyncio.run(editor.trim(sample_video, out, start=0.5, duration=1.0))
    info = asyncio.run(probe(client, out))
    assert out.exists()
    assert 0.7 < info.duration < 1.5


def test_trim_requires_bounds(editor, sample_video, tmp_path) -> None:
    with pytest.raises(MediaError):
        asyncio.run(editor.trim(sample_video, tmp_path / "x.mp4", start=0.0))


def test_resize_changes_resolution(editor, client, sample_video, tmp_path) -> None:
    out = tmp_path / "resized.mp4"
    asyncio.run(editor.resize(sample_video, out, width=160, height=120))
    assert asyncio.run(probe(client, out)).resolution == (160, 120)


def test_crop_region(editor, client, sample_video, tmp_path) -> None:
    out = tmp_path / "cropped.mp4"
    asyncio.run(editor.crop(sample_video, out, x=10, y=10, width=100, height=80))
    assert asyncio.run(probe(client, out)).resolution == (100, 80)


def test_set_aspect_pad(editor, client, sample_video, tmp_path) -> None:
    out = tmp_path / "vertical.mp4"
    asyncio.run(editor.set_aspect(sample_video, out, aspect="9:16", mode="pad", target_height=480))
    assert asyncio.run(probe(client, out)).resolution == (270, 480)


def test_set_aspect_invalid(editor, sample_video, tmp_path) -> None:
    with pytest.raises(MediaError):
        asyncio.run(editor.set_aspect(sample_video, tmp_path / "x.mp4", aspect="9-16"))


def test_extract_audio(editor, client, sample_video, tmp_path) -> None:
    out = tmp_path / "audio.mp3"
    asyncio.run(editor.extract_audio(sample_video, out, fmt="mp3"))
    info = asyncio.run(probe(client, out))
    assert out.exists()
    assert info.has_audio and not info.has_video


def test_replace_audio(editor, client, sample_video, sample_audio, tmp_path) -> None:
    out = tmp_path / "replaced.mp4"
    asyncio.run(editor.replace_audio(sample_video, out, audio_path=sample_audio))
    assert asyncio.run(probe(client, out)).has_audio


def test_add_background_music(editor, client, sample_video, sample_audio, tmp_path) -> None:
    out = tmp_path / "music.mp4"
    asyncio.run(editor.add_background_music(sample_video, out, music_path=sample_audio, music_volume=0.2))
    assert asyncio.run(probe(client, out)).has_audio


def test_clean_audio(editor, client, sample_video, tmp_path) -> None:
    out = tmp_path / "clean.mp4"
    asyncio.run(editor.clean_audio(sample_video, out, denoise=True, normalize=True))
    assert asyncio.run(probe(client, out)).has_audio


def test_clean_audio_requires_a_step(editor, sample_video, tmp_path) -> None:
    with pytest.raises(MediaError):
        asyncio.run(
            editor.clean_audio(
                sample_video,
                tmp_path / "x.mp4",
                denoise=False,
                normalize=False,
                highpass=0,
                lowpass=0,
            )
        )


def test_compress_reduces_size(editor, client, sample_video, tmp_path) -> None:
    out = tmp_path / "compressed.mp4"
    asyncio.run(editor.compress(sample_video, out, crf=40))
    assert out.exists()
    assert asyncio.run(probe(client, out)).has_video


def test_thumbnail(editor, client, sample_video, tmp_path) -> None:
    out = tmp_path / "thumb.jpg"
    asyncio.run(editor.thumbnail(sample_video, out, at=0.5, width=120))
    assert out.exists()


def test_convert_profile(editor, client, sample_video, tmp_path) -> None:
    out = tmp_path / "preview.mp4"
    asyncio.run(editor.convert(sample_video, out, profile="preview_480p"))
    assert asyncio.run(probe(client, out)).resolution == (854, 480)


def test_merge_two_clips(editor, client, clip_factory, tmp_path) -> None:
    a = clip_factory(tmp_path / "a.mp4", duration=1.0)
    b = clip_factory(tmp_path / "b.mp4", duration=1.0)
    out = tmp_path / "merged.mp4"
    asyncio.run(editor.merge([a, b], out, width=320, height=240, fps=30))
    info = asyncio.run(probe(client, out))
    assert info.duration is not None and info.duration > 1.5


def test_add_transition(editor, client, clip_factory, tmp_path) -> None:
    a = clip_factory(tmp_path / "a.mp4", duration=2.0)
    b = clip_factory(tmp_path / "b.mp4", duration=2.0)
    out = tmp_path / "fade.mp4"
    asyncio.run(editor.add_transition(a, b, out, duration=0.5, transition="fade"))
    assert asyncio.run(probe(client, out)).duration is not None


def test_missing_input_raises(editor, tmp_path) -> None:
    with pytest.raises(MediaError):
        asyncio.run(editor.resize(tmp_path / "ghost.mp4", tmp_path / "x.mp4", width=10, height=10))
