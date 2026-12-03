"""Subtitle generation and rendering (Phase 6).

Generates timed subtitle cues from narration text, serialises them to SRT /
WebVTT, and burns them into (or muxes them onto) a video with FFmpeg's
``subtitles`` and ``mov_text`` filters. All paths are escaped safely for the
filter parser via :func:`core.media.ffmpeg.escape_filter_path`.
"""

from __future__ import annotations

import re
from pathlib import Path

from .errors import FFmpegError, MediaError
from .ffmpeg import FFmpegClient, escape_filter_path
from .schemas import SubtitleCue, _fmt_srt  # noqa: PLC2701 - shared formatter

_SRT_TIME = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)


# --------------------------------------------------------------------------
# generation
# --------------------------------------------------------------------------
def split_text(text: str, *, max_chars: int = 90) -> list[str]:
    """Split *text* into caption-sized chunks on sentence/word boundaries."""
    text = " ".join(text.split())
    if not text:
        return []
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks: list[str] = []
    for sentence in sentences:
        if len(sentence) <= max_chars:
            chunks.append(sentence)
            continue
        current = ""
        for word in sentence.split():
            if len(current) + len(word) + 1 > max_chars and current:
                chunks.append(current)
                current = word
            else:
                current = f"{current} {word}".strip()
        if current:
            chunks.append(current)
    return chunks


def cues_from_text(
    text: str,
    *,
    start: float = 0.0,
    total_duration: float | None = None,
    max_chars: int = 90,
) -> list[SubtitleCue]:
    """Build timed cues for *text*.

    When *total_duration* is given, each chunk's on-screen time is weighted by
    its character length so the captions fill the whole span; otherwise each
    cue gets a default reading time (chars / 15 cps, clamped).
    """
    chunks = split_text(text, max_chars=max_chars)
    if not chunks:
        return []
    if total_duration is None:
        cues: list[SubtitleCue] = []
        cursor = start
        for chunk in chunks:
            span = max(1.0, min(6.0, len(chunk) / 15.0))
            cues.append(SubtitleCue(start=round(cursor, 3), end=round(cursor + span, 3), text=chunk))
            cursor += span
        return cues

    total_chars = sum(len(c) for c in chunks) or 1
    cues = []
    cursor = start
    for chunk in chunks:
        span = total_duration * (len(chunk) / total_chars)
        cues.append(SubtitleCue(start=round(cursor, 3), end=round(cursor + span, 3), text=chunk))
        cursor += span
    return cues


def cues_to_srt(cues: list[SubtitleCue]) -> str:
    """Serialise cues to SRT text."""
    return "\n".join(cue.to_srt(i) for i, cue in enumerate(cues, start=1))


def cues_to_vtt(cues: list[SubtitleCue]) -> str:
    """Serialise cues to WebVTT text."""
    lines = ["WEBVTT", ""]
    for i, cue in enumerate(cues, start=1):
        lines.append(str(i))
        lines.append(f"{_fmt_vtt(cue.start)} --> {_fmt_vtt(cue.end)}")
        lines.append(cue.text.strip())
        lines.append("")
    return "\n".join(lines)


def _fmt_vtt(seconds: float) -> str:
    return _fmt_srt(seconds).replace(",", ".")


def parse_srt(text: str) -> list[SubtitleCue]:
    """Parse SRT text back into cues (tolerant of extra blank lines)."""
    cues: list[SubtitleCue] = []
    blocks = re.split(r"\r?\n\r?\n+", text.strip())
    for block in blocks:
        lines = [ln for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        time_index = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if time_index is None:
            continue
        match = _SRT_TIME.search(lines[time_index])
        if not match:
            continue
        start = _to_seconds(match.group(1), match.group(2), match.group(3), match.group(4))
        end = _to_seconds(match.group(5), match.group(6), match.group(7), match.group(8))
        body = " ".join(lines[time_index + 1 :]).strip()
        cues.append(SubtitleCue(start=start, end=end, text=body))
    return cues


def _to_seconds(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def write_srt(path: Path | str, cues: list[SubtitleCue]) -> Path:
    """Write *cues* to an SRT file and return the path."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(cues_to_srt(cues), encoding="utf-8")
    return target


# --------------------------------------------------------------------------
# rendering
# --------------------------------------------------------------------------
DEFAULT_STYLE = {
    "FontName": "Arial",
    "FontSize": "24",
    "PrimaryColour": "&H00FFFFFF",
    "OutlineColour": "&H00000000",
    "BorderStyle": "1",
    "Outline": "2",
    "Shadow": "0",
    "Alignment": "2",
    "MarginV": "40",
}


def _force_style(style: dict[str, str] | None) -> str:
    merged = {**DEFAULT_STYLE, **(style or {})}
    return ",".join(f"{key}={value}" for key, value in merged.items())


async def burn_subtitles(
    client: FFmpegClient,
    input_path: Path | str,
    output_path: Path | str,
    subtitle_path: Path | str,
    *,
    style: dict[str, str] | None = None,
    scale: tuple[int, int] | None = None,
    fps: int | None = None,
    crf: int = 21,
    timeout: float | None = 300.0,
) -> Path:
    """Burn captions into the video stream (re-encodes the video).

    When *scale* (width, height) is given the video is first fitted/padded to
    that size, so a burn can double as the final profile export.
    """
    source = Path(input_path)
    target = Path(output_path)
    subs = Path(subtitle_path)
    if not subs.exists():
        raise MediaError(f"Subtitle file not found: {subs}")
    target.parent.mkdir(parents=True, exist_ok=True)
    filters = []
    if scale is not None:
        w, h = scale
        filters.append(
            f"scale={w}:{h}:force_original_aspect_ratio=decrease,"
            f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1"
        )
    filters.append(
        f"subtitles='{escape_filter_path(subs)}':force_style='{_force_style(style)}'"
    )
    vf = ",".join(filters)
    args = ["-y", "-i", str(source), "-vf", vf, "-c:v", "libx264", "-crf", str(crf)]
    if fps is not None:
        args += ["-r", str(fps)]
    args += [
        "-preset",
        "medium",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-movflags",
        "+faststart",
        str(target),
    ]
    result = await client.run(args, timeout=timeout)
    if not result.ok:
        raise FFmpegError(
            result.error or "Subtitle burn failed.",
            command=" ".join(args),
            stderr=result.tail(),
        )
    return target


async def mux_subtitles(
    client: FFmpegClient,
    input_path: Path | str,
    output_path: Path | str,
    subtitle_path: Path | str,
    *,
    timeout: float | None = 120.0,
) -> Path:
    """Attach captions as a soft (toggleable) subtitle track."""
    source = Path(input_path)
    target = Path(output_path)
    subs = Path(subtitle_path)
    if not subs.exists():
        raise MediaError(f"Subtitle file not found: {subs}")
    target.parent.mkdir(parents=True, exist_ok=True)
    args = [
        "-y",
        "-i",
        str(source),
        "-i",
        str(subs),
        "-c",
        "copy",
        "-c:s",
        "mov_text",
        "-metadata:s:s:0",
        "language=eng",
        str(target),
    ]
    result = await client.run(args, timeout=timeout)
    if not result.ok:
        raise FFmpegError(
            result.error or "Subtitle mux failed.",
            command=" ".join(args),
            stderr=result.tail(),
        )
    return target
