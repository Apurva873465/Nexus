"""Typed schemas for the media studio (Phase 6)."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class MediaKind(str, Enum):
    """Broad classification of a probed media file."""

    VIDEO = "video"
    AUDIO = "audio"
    IMAGE = "image"
    UNKNOWN = "unknown"


class StreamInfo(BaseModel):
    """One elementary stream (video/audio/subtitle)."""

    index: int
    codec_type: str
    codec_name: str | None = None
    width: int | None = None
    height: int | None = None
    frame_rate: float | None = None
    sample_rate: int | None = None
    channels: int | None = None
    duration: float | None = None
    bit_rate: int | None = None


class FormatInfo(BaseModel):
    """The container/format summary."""

    format_name: str | None = None
    duration: float | None = None
    size_bytes: int | None = None
    bit_rate: int | None = None


class MediaInfo(BaseModel):
    """Full ffprobe result for a media file."""

    path: str
    kind: MediaKind = MediaKind.UNKNOWN
    format: FormatInfo = Field(default_factory=FormatInfo)
    streams: list[StreamInfo] = Field(default_factory=list)

    # -- convenience ------------------------------------------------------
    @property
    def video(self) -> StreamInfo | None:
        return next((s for s in self.streams if s.codec_type == "video"), None)

    @property
    def audio(self) -> StreamInfo | None:
        return next((s for s in self.streams if s.codec_type == "audio"), None)

    @property
    def duration(self) -> float | None:
        return self.format.duration or (self.video.duration if self.video else None)

    @property
    def has_video(self) -> bool:
        return self.video is not None

    @property
    def has_audio(self) -> bool:
        return self.audio is not None

    @property
    def resolution(self) -> tuple[int, int] | None:
        video = self.video
        if video and video.width and video.height:
            return video.width, video.height
        return None

    def summary(self) -> str:
        """One-line human summary used in tool output."""
        bits = [f"{self.path} ({self.kind.value}"]
        if self.resolution:
            bits.append(f" {self.resolution[0]}x{self.resolution[1]}")
        if self.duration:
            bits.append(f" {self.duration:.2f}s")
        if self.video and self.video.codec_name:
            bits.append(f" {self.video.codec_name}")
        if self.audio and self.audio.codec_name:
            bits.append(f" +{self.audio.codec_name}")
        return "".join(bits) + ")"


class ExportProfile(BaseModel):
    """A named, reusable encode target (resolution + codecs + bitrate)."""

    name: str
    description: str
    width: int
    height: int
    fps: int = 30
    video_codec: str = "libx264"
    audio_codec: str = "aac"
    audio_bitrate: str = "128k"
    crf: int = 23
    preset: str = "medium"
    pix_fmt: str = "yuv420p"
    container: str = "mp4"
    aspect: str | None = None


class RenderStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    CANCELLED = "cancelled"


class RenderJob(BaseModel):
    """A tracked render/encode job with live progress."""

    id: str
    label: str
    output: str
    status: RenderStatus = RenderStatus.QUEUED
    progress: float = 0.0
    duration: float | None = None
    started_at: float | None = None
    finished_at: float | None = None
    command: str = ""
    error: str | None = None
    duration_s: float | None = None


class SubtitleCue(BaseModel):
    """A single subtitle cue."""

    start: float
    end: float
    text: str

    def to_srt(self, index: int) -> str:
        return (
            f"{index}\n{_fmt_srt(self.start)} --> {_fmt_srt(self.end)}\n{self.text.strip()}\n"
        )


def _fmt_srt(seconds: float) -> str:
    if seconds < 0:
        seconds = 0.0
    ms = int(round(seconds * 1000))
    hours, ms = divmod(ms, 3_600_000)
    minutes, ms = divmod(ms, 60_000)
    secs, ms = divmod(ms, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


class Voice(BaseModel):
    """A text-to-speech voice offered by a provider."""

    id: str
    label: str
    language: str = ""
    gender: str = ""


class TTSResult(BaseModel):
    """The outcome of a text-to-speech synthesis."""

    path: str
    provider: str
    voice: str
    duration: float | None = None


class ScenePlan(BaseModel):
    """One storyboard scene in an automated video build."""

    index: int
    narration: str
    visual_prompt: str
    duration: float = 5.0
    image_path: str | None = None
    audio_path: str | None = None


class Storyboard(BaseModel):
    """A full storyboard produced from a script or topic."""

    title: str
    script: str
    scenes: list[ScenePlan] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def total_duration(self) -> float:
        return round(sum(scene.duration for scene in self.scenes), 3)
