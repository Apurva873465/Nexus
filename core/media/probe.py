"""Media metadata inspection via ffprobe (Phase 6).

Produces a :class:`~core.media.schemas.MediaInfo` from any file FFmpeg can
read: container/format, per-stream codecs, resolution, frame rate, audio
sample rate/channels, and duration.
"""

from __future__ import annotations

import json
from pathlib import Path

from .errors import MediaProbeError
from .ffmpeg import FFmpegClient
from .schemas import FormatInfo, MediaInfo, MediaKind, StreamInfo

_IMAGE_CODECS = {"png", "mjpeg", "bmp", "gif", "webp", "tiff", "jpeg", "jpegls"}


def _to_float(value: object) -> float | None:
    if value in (None, "N/A", ""):
        return None
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None


def _to_int(value: object) -> int | None:
    if value in (None, "N/A", ""):
        return None
    try:
        return int(float(str(value)))
    except (TypeError, ValueError):
        return None


def _frame_rate(raw: str | None) -> float | None:
    if not raw or "/" not in raw:
        return _to_float(raw)
    num, _, den = raw.partition("/")
    try:
        denom = float(den)
        return round(float(num) / denom, 3) if denom else None
    except (TypeError, ValueError):
        return None


def parse_probe(payload: dict, *, path: str) -> MediaInfo:
    """Turn a raw ffprobe JSON document into a :class:`MediaInfo`."""
    fmt = payload.get("format") or {}
    streams: list[StreamInfo] = []
    for raw in payload.get("streams") or []:
        streams.append(
            StreamInfo(
                index=_to_int(raw.get("index")) or 0,
                codec_type=str(raw.get("codec_type") or "unknown"),
                codec_name=raw.get("codec_name"),
                width=_to_int(raw.get("width")),
                height=_to_int(raw.get("height")),
                frame_rate=_frame_rate(raw.get("avg_frame_rate") or raw.get("r_frame_rate")),
                sample_rate=_to_int(raw.get("sample_rate")),
                channels=_to_int(raw.get("channels")),
                duration=_to_float(raw.get("duration")),
                bit_rate=_to_int(raw.get("bit_rate")),
            )
        )

    kind = MediaKind.UNKNOWN
    video = next((s for s in streams if s.codec_type == "video"), None)
    if video is not None:
        if video.codec_name in _IMAGE_CODECS and video.duration is None:
            kind = MediaKind.IMAGE
        else:
            kind = MediaKind.VIDEO
    elif any(s.codec_type == "audio" for s in streams):
        kind = MediaKind.AUDIO

    return MediaInfo(
        path=path,
        kind=kind,
        format=FormatInfo(
            format_name=fmt.get("format_name"),
            duration=_to_float(fmt.get("duration")),
            size_bytes=_to_int(fmt.get("size")),
            bit_rate=_to_int(fmt.get("bit_rate")),
        ),
        streams=streams,
    )


async def probe(client: FFmpegClient, path: Path | str, *, timeout: float = 30.0) -> MediaInfo:
    """Inspect *path* with ffprobe and return structured metadata."""
    target = Path(path)
    if not target.exists():
        raise MediaProbeError(f"File not found: {target}")
    if not target.is_file():
        raise MediaProbeError(f"Not a file: {target}")
    result = await client.run(
        [
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(target),
        ],
        timeout=timeout,
        tool="ffprobe",
    )
    if not result.ok:
        raise MediaProbeError(
            f"ffprobe could not read '{target.name}': {result.error or 'unknown error'}\n"
            f"{result.tail(800)}"
        )
    try:
        payload = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise MediaProbeError(f"ffprobe returned invalid JSON for '{target.name}'.") from exc
    return parse_probe(payload, path=str(target))
