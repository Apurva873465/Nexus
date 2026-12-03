"""Phase 6: the FFmpeg client, ffprobe parsing and media schemas."""

from __future__ import annotations

import asyncio

import pytest

from core.media import FFmpegClient, MediaKind, probe
from core.media.errors import MediaProbeError
from core.media.ffmpeg import escape_filter_path
from core.media.probe import parse_probe

pytestmark = pytest.mark.skipif(
    not FFmpegClient().available, reason="FFmpeg/ffprobe are not available on this machine."
)


def test_client_available_and_status(client: FFmpegClient) -> None:
    assert client.available is True
    status = client.status()
    assert status["available"] is True
    assert status["ffmpeg"] and status["ffprobe"]


def test_client_version(client: FFmpegClient) -> None:
    version = client.version()
    assert version is None or isinstance(version, str)


def test_probe_real_video(client: FFmpegClient, sample_video) -> None:
    info = asyncio.run(probe(client, sample_video))
    assert info.kind is MediaKind.VIDEO
    assert info.has_video and info.has_audio
    assert info.resolution == (320, 240)
    assert info.duration is not None and 1.5 < info.duration < 2.6
    assert info.video.codec_name == "h264"
    assert info.audio.codec_name == "aac"
    assert "video" in info.summary()


def test_probe_missing_file(client: FFmpegClient, tmp_path) -> None:
    with pytest.raises(MediaProbeError):
        asyncio.run(probe(client, tmp_path / "nope.mp4"))


def test_parse_probe_synthetic_payload() -> None:
    payload = {
        "format": {"format_name": "mov,mp4", "duration": "12.5", "size": "1000", "bit_rate": "800"},
        "streams": [
            {
                "index": 0,
                "codec_type": "video",
                "codec_name": "h264",
                "width": 1920,
                "height": 1080,
                "avg_frame_rate": "30000/1001",
                "duration": "12.5",
            },
            {
                "index": 1,
                "codec_type": "audio",
                "codec_name": "aac",
                "sample_rate": "48000",
                "channels": 2,
            },
        ],
    }
    info = parse_probe(payload, path="clip.mp4")
    assert info.kind is MediaKind.VIDEO
    assert info.format.duration == 12.5
    assert info.resolution == (1920, 1080)
    assert round(info.video.frame_rate, 2) == 29.97
    assert info.audio.sample_rate == 48000 and info.audio.channels == 2


def test_parse_probe_image_and_audio_kinds() -> None:
    image = parse_probe(
        {"streams": [{"index": 0, "codec_type": "video", "codec_name": "png", "width": 100, "height": 50}]},
        path="pic.png",
    )
    assert image.kind is MediaKind.IMAGE

    audio = parse_probe(
        {"streams": [{"index": 0, "codec_type": "audio", "codec_name": "mp3"}]},
        path="song.mp3",
    )
    assert audio.kind is MediaKind.AUDIO
    assert audio.has_video is False


def test_escape_filter_path_windows_style() -> None:
    assert escape_filter_path("C:/a b/c.srt") == r"C\:/a b/c.srt"
    assert escape_filter_path("it's.srt").endswith("it\\'s.srt")
