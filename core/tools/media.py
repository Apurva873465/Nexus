"""Video and media tools (Phase 6).

These tools expose the media studio to the agent and the API. Every call goes
through the same Phase 5 :class:`~core.execution.runner.ToolRunner` pipeline
(validate -> risk -> policy -> approval -> execute -> audit), so media work is
governed like every other capability.

Read-only inspection is SAFE; anything that writes, re-encodes or renders is
MODERATE (and held for approval only when the guard policy judges it risky).
Inputs are resolved inside the workspace; a path that escapes it is rejected.
"""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..permissions.base import PermissionLevel
from ..permissions.risk import RiskAssessment
from .base import Tool, ToolContext, ToolResult
from .errors import ToolExecutionError, ToolValidationError
from .paths import resolve_within

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ..media.studio import MediaStudio


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _studio(context: ToolContext) -> "MediaStudio":
    runtime = context.metadata.get("runtime")
    studio = getattr(runtime, "media", None) if runtime is not None else None
    if studio is None:
        raise ToolExecutionError("The media studio is not available for this run.")
    if not studio.available:
        raise ToolExecutionError(
            "FFmpeg/ffprobe were not found, so media operations are unavailable."
        )
    return studio


def _resolve(context: ToolContext, value: str, *, must_exist: bool = False) -> Path:
    """Resolve a workspace-relative (or in-workspace absolute) path."""
    root = Path(context.workspace_root).resolve()
    candidate = Path(str(value))
    if candidate.is_absolute():
        try:
            candidate.resolve().relative_to(root)
        except (ValueError, OSError) as exc:
            raise ToolValidationError(
                f"Path '{value}' is outside the Nexus workspace."
            ) from exc
        target = candidate.resolve()
    else:
        target = resolve_within(root, candidate)
    if must_exist and not target.exists():
        raise ToolExecutionError(f"File not found: {value}")
    return target


def _output(context: ToolContext, value: str | None, *, default_name: str) -> Path:
    if value:
        return _resolve(context, value)
    out_dir = Path(context.workspace_root) / "outputs" / "videos"
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir / default_name


def _slug(text: str, *, fallback: str = "clip") -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return (slug or fallback)[:48]


def _relative(context: ToolContext, path: Path | str) -> str:
    candidate = Path(path)
    try:
        return str(candidate.relative_to(Path(context.workspace_root).resolve()))
    except ValueError:
        return str(candidate)


class _MediaTool(Tool):
    """Shared base for media tools."""

    category = "media"
    run_timeout = 600.0


# --------------------------------------------------------------------------
# status / catalog (read-only)
# --------------------------------------------------------------------------
class MediaStatusTool(_MediaTool):
    name = "media_status"
    description = "Report FFmpeg availability, export profiles, TTS and asset providers."
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        status = studio.status()
        available = "available" if status["available"] else "unavailable"
        lines = [f"Media engine: {available} (ffmpeg {status['ffmpeg'].get('version')})"]
        lines.append("Export profiles: " + ", ".join(status["profiles"]))
        lines.append(
            "TTS providers: "
            + ", ".join(
                f"{p['name']}{'' if p['available'] else ' (unavailable)'} "
                f"{'(default)' if p['default'] else ''}".strip()
                for p in status["tts"]["providers"]
            )
        )
        lines.append(
            "Asset providers: "
            + ", ".join(
                f"{p['name']}{'' if p['available'] else ' (unavailable)'} "
                f"{'(default)' if p['default'] else ''}".strip()
                for p in status["assets"]["providers"]
            )
        )
        return ToolResult.success("\n".join(lines), data=status)


class ListExportProfilesTool(_MediaTool):
    name = "list_export_profiles"
    description = "List the available video export profiles and their settings."
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..media.profiles import list_profiles

        profiles = list_profiles()
        lines = [
            f"- {p.name}: {p.width}x{p.height} @{p.fps}fps "
            f"{p.video_codec}/crf{p.crf} - {p.description}"
            for p in profiles
        ]
        return ToolResult.success(
            "Export profiles:\n" + "\n".join(lines),
            data={"profiles": [p.model_dump() for p in profiles]},
        )


class ListVideoCapabilitiesTool(_MediaTool):
    name = "list_video_capabilities"
    description = "List the advanced video capability presets (Shorts, Reels, explainer, ...)."
    parameters = {
        "type": "object",
        "properties": {
            "kind": {
                "type": "string",
                "enum": ["create", "edit"],
                "description": "Only list capabilities of this kind.",
            }
        },
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..media.capabilities import list_capabilities

        caps = list_capabilities()
        kind = arguments.get("kind")
        if kind:
            caps = [c for c in caps if c.kind == kind]
        lines = [f"- {c.name} [{c.kind}]: {c.description}" for c in caps]
        return ToolResult.success(
            "Video capabilities:\n" + "\n".join(lines),
            data={
                "capabilities": [
                    {
                        "name": c.name,
                        "kind": c.kind,
                        "profile": c.profile,
                        "burn_captions": c.burn_captions,
                        "visual_style": c.visual_style,
                        "description": c.description,
                    }
                    for c in caps
                ]
            },
        )


class InspectMediaTool(_MediaTool):
    name = "inspect_media"
    description = "Inspect a media file's metadata (duration, resolution, codecs, streams)."
    parameters = {
        "type": "object",
        "properties": {"path": {"type": "string", "description": "Workspace-relative media path."}},
        "required": ["path"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..media.probe import probe

        studio = _studio(context)
        target = _resolve(context, arguments["path"], must_exist=True)
        info = await probe(studio.client, target)
        data = info.model_dump(mode="json")
        lines = [
            f"{info.path}: {info.kind.value}",
            f"  duration: {info.duration}s",
            f"  resolution: {info.resolution}",
            f"  streams: {len(info.streams)}",
        ]
        for stream in info.streams:
            lines.append(
                f"    #{stream.index} {stream.codec_type} {stream.codec_name} "
                f"{stream.width or ''}x{stream.height or ''}".rstrip()
            )
        return ToolResult.success("\n".join(lines), data=data)


class RenderStatusTool(_MediaTool):
    name = "render_status"
    description = "Check the status/progress of media render jobs."
    parameters = {
        "type": "object",
        "properties": {
            "job_id": {"type": "string", "description": "A specific render job id."},
            "active_only": {"type": "boolean", "description": "Only active jobs (default false)."},
        },
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        job_id = arguments.get("job_id")
        if job_id:
            if not studio.render.has(job_id):
                raise ToolExecutionError(f"No render job with id '{job_id}'.")
            job = studio.render.get(job_id)
            return ToolResult.success(
                f"Render {job.id}: {job.status.value} {job.progress:.0%}", data=job.model_dump(mode="json")
            )
        jobs = studio.render.list(active_only=bool(arguments.get("active_only", False)))
        if not jobs:
            return ToolResult.success("No render jobs.", data={"jobs": []})
        lines = [
            f"- {j.id} [{j.status.value}] {j.progress:.0%} {j.label} -> {j.output}"
            for j in jobs
        ]
        return ToolResult.success(
            "Render jobs:\n" + "\n".join(lines),
            data={"jobs": [j.model_dump(mode="json") for j in jobs]},
        )


class ListTtsVoicesTool(_MediaTool):
    name = "list_tts_voices"
    description = "List the voices offered by a text-to-speech provider."
    parameters = {
        "type": "object",
        "properties": {"provider": {"type": "string", "description": "TTS provider name (default: current)."}},
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        provider = studio.tts.get(arguments.get("provider"))
        if not provider.available:
            raise ToolExecutionError(f"TTS provider '{provider.name}' is not available.")
        voices = await provider.list_voices()
        lines = [f"- {v.id} ({v.language}, {v.gender}): {v.label}" for v in voices]
        return ToolResult.success(
            f"{provider.name} voices ({len(voices)}):\n" + "\n".join(lines),
            data={"provider": provider.name, "voices": [v.model_dump() for v in voices]},
        )


# --------------------------------------------------------------------------
# editing operations
# --------------------------------------------------------------------------
class TrimVideoTool(_MediaTool):
    name = "trim_video"
    description = "Cut a clip out of a video (by start/end or start/duration)."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string", "description": "Workspace-relative source video."},
            "output": {"type": "string", "description": "Workspace-relative output path."},
            "start": {"type": "number", "description": "Start time in seconds."},
            "end": {"type": "number", "description": "End time in seconds (optional)."},
            "duration": {"type": "number", "description": "Clip length in seconds (optional)."},
            "stream_copy": {"type": "boolean", "description": "Copy streams without re-encoding."},
        },
        "required": ["input", "start"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-trim.mp4")
        await studio.editor.trim(
            source,
            output,
            start=float(arguments["start"]),
            end=arguments.get("end"),
            duration=arguments.get("duration"),
            reencode=not bool(arguments.get("stream_copy", False)),
        )
        return ToolResult.success(
            f"Trimmed {_relative(context, source)} -> {_relative(context, output)}.",
            data={"output": str(output)},
        )


class MergeVideosTool(_MediaTool):
    name = "merge_videos"
    description = "Concatenate several clips (scaled/padded to a common size) in order."
    parameters = {
        "type": "object",
        "properties": {
            "inputs": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Workspace-relative clip paths, in order.",
            },
            "output": {"type": "string", "description": "Workspace-relative output path."},
            "width": {"type": "integer", "description": "Target width (optional)."},
            "height": {"type": "integer", "description": "Target height (optional)."},
            "fps": {"type": "integer", "description": "Target frame rate (default 30)."},
        },
        "required": ["inputs"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    run_timeout = 900.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        inputs = [_resolve(context, p, must_exist=True) for p in arguments["inputs"]]
        if len(inputs) < 2:
            raise ToolValidationError("Provide at least two clips to merge.")
        output = _output(context, arguments.get("output"), default_name="merged.mp4")
        await studio.editor.merge(
            inputs,
            output,
            width=arguments.get("width"),
            height=arguments.get("height"),
            fps=int(arguments.get("fps", 30)),
        )
        return ToolResult.success(
            f"Merged {len(inputs)} clips -> {_relative(context, output)}.",
            data={"output": str(output), "clips": len(inputs)},
        )


class CropVideoTool(_MediaTool):
    name = "crop_video"
    description = "Crop a rectangular region out of a video."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "x": {"type": "integer", "description": "Left offset in pixels."},
            "y": {"type": "integer", "description": "Top offset in pixels."},
            "width": {"type": "integer", "description": "Crop width in pixels."},
            "height": {"type": "integer", "description": "Crop height in pixels."},
        },
        "required": ["input", "x", "y", "width", "height"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-crop.mp4")
        await studio.editor.crop(
            source,
            output,
            x=int(arguments["x"]),
            y=int(arguments["y"]),
            width=int(arguments["width"]),
            height=int(arguments["height"]),
        )
        return ToolResult.success(f"Cropped -> {_relative(context, output)}.", data={"output": str(output)})


class ResizeVideoTool(_MediaTool):
    name = "resize_video"
    description = "Resize a video to an exact width and height."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "width": {"type": "integer"},
            "height": {"type": "integer"},
        },
        "required": ["input", "width", "height"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-resized.mp4")
        await studio.editor.resize(
            source, output, width=int(arguments["width"]), height=int(arguments["height"])
        )
        return ToolResult.success(f"Resized -> {_relative(context, output)}.", data={"output": str(output)})


class ConvertAspectTool(_MediaTool):
    name = "convert_aspect"
    description = "Convert a video to an aspect ratio, padding (pad) or cropping (crop)."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "aspect": {"type": "string", "description": "Aspect ratio such as '9:16' or '16:9'."},
            "mode": {"type": "string", "enum": ["pad", "crop"], "description": "How to fit (default pad)."},
            "target_height": {"type": "integer", "description": "Output height in pixels (default 1920)."},
            "background": {"type": "string", "description": "Pad colour (default black)."},
        },
        "required": ["input", "aspect"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-{arguments['aspect'].replace(':', 'x')}.mp4")
        await studio.editor.set_aspect(
            source,
            output,
            aspect=arguments["aspect"],
            mode=arguments.get("mode", "pad"),
            background=arguments.get("background", "black"),
            target_height=int(arguments.get("target_height", 1920)),
        )
        return ToolResult.success(
            f"Converted to {arguments['aspect']} -> {_relative(context, output)}.",
            data={"output": str(output)},
        )


class ExtractAudioTool(_MediaTool):
    name = "extract_audio"
    description = "Extract the audio track from a video to an audio file."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "format": {"type": "string", "enum": ["mp3", "m4a", "aac", "wav", "opus"]},
            "bitrate": {"type": "string", "description": "Audio bitrate (default 192k)."},
        },
        "required": ["input"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        fmt = arguments.get("format", "mp3")
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}.{fmt}")
        await studio.editor.extract_audio(
            source, output, fmt=fmt, bitrate=arguments.get("bitrate", "192k")
        )
        return ToolResult.success(f"Extracted audio -> {_relative(context, output)}.", data={"output": str(output)})


class ReplaceAudioTool(_MediaTool):
    name = "replace_audio"
    description = "Replace a video's audio track with another audio file."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "audio": {"type": "string", "description": "Workspace-relative replacement audio."},
            "output": {"type": "string"},
        },
        "required": ["input", "audio"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        audio = _resolve(context, arguments["audio"], must_exist=True)
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-newaudio.mp4")
        await studio.editor.replace_audio(source, output, audio_path=audio)
        return ToolResult.success(f"Replaced audio -> {_relative(context, output)}.", data={"output": str(output)})


class AddBackgroundMusicTool(_MediaTool):
    name = "add_background_music"
    description = "Mix a background music track under the existing audio."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "music": {"type": "string", "description": "Workspace-relative music file."},
            "output": {"type": "string"},
            "music_volume": {"type": "number", "description": "Music volume 0-1 (default 0.3)."},
            "original_volume": {"type": "number", "description": "Original audio volume (default 1.0)."},
        },
        "required": ["input", "music"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        music = _resolve(context, arguments["music"], must_exist=True)
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-music.mp4")
        await studio.editor.add_background_music(
            source,
            output,
            music_path=music,
            music_volume=float(arguments.get("music_volume", 0.3)),
            original_volume=float(arguments.get("original_volume", 1.0)),
        )
        return ToolResult.success(f"Added music -> {_relative(context, output)}.", data={"output": str(output)})


class CompressVideoTool(_MediaTool):
    name = "compress_video"
    description = "Re-encode a video at a higher CRF to reduce its file size."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "crf": {"type": "integer", "description": "Quality 0-51 (higher = smaller; default 28)."},
            "preset": {"type": "string", "description": "x264 speed preset (default medium)."},
        },
        "required": ["input"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-compressed.mp4")
        await studio.editor.compress(
            source, output, crf=int(arguments.get("crf", 28)), preset=arguments.get("preset", "medium")
        )
        before = source.stat().st_size
        after = output.stat().st_size
        return ToolResult.success(
            f"Compressed to {after // 1024} KiB (was {before // 1024} KiB).",
            data={"output": str(output), "before_bytes": before, "after_bytes": after},
        )


class GenerateThumbnailTool(_MediaTool):
    name = "generate_thumbnail"
    description = "Extract a still image (thumbnail) from a video at a given time."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "at": {"type": "number", "description": "Timestamp in seconds (default 0)."},
            "width": {"type": "integer", "description": "Optional output width in pixels."},
        },
        "required": ["input"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-thumb.jpg")
        await studio.editor.thumbnail(
            source, output, at=float(arguments.get("at", 0.0)), width=arguments.get("width")
        )
        return ToolResult.success(f"Thumbnail -> {_relative(context, output)}.", data={"output": str(output)})


class ExportVideoTool(_MediaTool):
    name = "export_video"
    description = "Export a video to a named export profile (resolution + codecs)."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "profile": {"type": "string", "description": "Export profile name, e.g. youtube_shorts."},
            "fit": {"type": "string", "enum": ["pad", "crop"], "description": "How to fit (default pad)."},
        },
        "required": ["input", "profile"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        profile = arguments["profile"]
        output = _output(
            context, arguments.get("output"), default_name=f"{source.stem}-{_slug(profile)}.mp4"
        )
        await studio.editor.convert(source, output, profile=profile, fit=arguments.get("fit", "pad"))
        return ToolResult.success(
            f"Exported with profile '{profile}' -> {_relative(context, output)}.",
            data={"output": str(output), "profile": profile},
        )


class AddTransitionTool(_MediaTool):
    name = "add_transition"
    description = "Join two clips with a cross-fade transition."
    parameters = {
        "type": "object",
        "properties": {
            "first": {"type": "string"},
            "second": {"type": "string"},
            "output": {"type": "string"},
            "duration": {"type": "number", "description": "Transition length in seconds (default 0.5)."},
            "transition": {
                "type": "string",
                "description": "xfade transition name (default fade; e.g. wipeleft, slideup, dissolve).",
            },
        },
        "required": ["first", "second"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        first = _resolve(context, arguments["first"], must_exist=True)
        second = _resolve(context, arguments["second"], must_exist=True)
        output = _output(context, arguments.get("output"), default_name=f"{first.stem}-transition.mp4")
        await studio.editor.add_transition(
            first,
            second,
            output,
            duration=float(arguments.get("duration", 0.5)),
            transition=arguments.get("transition", "fade"),
        )
        return ToolResult.success(f"Transition -> {_relative(context, output)}.", data={"output": str(output)})


class CleanAudioTool(_MediaTool):
    name = "clean_audio"
    description = "Clean up a video/audio track: denoise and loudness-normalise."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "denoise": {"type": "boolean", "description": "Apply denoise (default true)."},
            "normalize": {"type": "boolean", "description": "Loudness-normalise (default true)."},
        },
        "required": ["input"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    run_timeout = 900.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        output = _output(context, arguments.get("output"), default_name=f"{source.stem}-clean.mp4")
        await studio.editor.clean_audio(
            source,
            output,
            denoise=bool(arguments.get("denoise", True)),
            normalize=bool(arguments.get("normalize", True)),
        )
        return ToolResult.success(f"Cleaned audio -> {_relative(context, output)}.", data={"output": str(output)})


# --------------------------------------------------------------------------
# subtitles / captions
# --------------------------------------------------------------------------
class GenerateSubtitlesTool(_MediaTool):
    name = "generate_subtitles"
    description = "Generate a timed SRT subtitle file from a script/transcript."
    parameters = {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "The narration/transcript text."},
            "output": {"type": "string", "description": "Workspace-relative .srt output path."},
            "total_duration": {"type": "number", "description": "Total span in seconds (optional)."},
            "start": {"type": "number", "description": "Start time in seconds (default 0)."},
            "max_chars": {"type": "integer", "description": "Max characters per caption (default 90)."},
        },
        "required": ["text"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.LOW

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..media.subtitles import cues_from_text, write_srt

        _studio(context)
        output = _output(context, arguments.get("output"), default_name="captions.srt")
        cues = cues_from_text(
            arguments["text"],
            start=float(arguments.get("start", 0.0)),
            total_duration=arguments.get("total_duration"),
            max_chars=int(arguments.get("max_chars", 90)),
        )
        if not cues:
            raise ToolExecutionError("No caption text was produced from the supplied text.")
        write_srt(output, cues)
        return ToolResult.success(
            f"Wrote {len(cues)} caption cue(s) -> {_relative(context, output)}.",
            data={"output": str(output), "cues": len(cues)},
        )


class BurnCaptionsTool(_MediaTool):
    name = "burn_captions"
    description = "Add captions to a video: burn them in, or mux them as a soft track."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string"},
            "output": {"type": "string"},
            "subtitles": {"type": "string", "description": "Workspace-relative .srt file (optional)."},
            "text": {"type": "string", "description": "Caption text to time across the video (used if no .srt)."},
            "mode": {"type": "string", "enum": ["burn", "soft"], "description": "Burn in or soft mux (default burn)."},
            "scale_width": {"type": "integer", "description": "Optional output width for the burn export."},
            "scale_height": {"type": "integer", "description": "Optional output height for the burn export."},
        },
        "required": ["input"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    run_timeout = 900.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..media.probe import probe
        from ..media.subtitles import burn_subtitles, cues_from_text, mux_subtitles, write_srt

        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        mode = arguments.get("mode", "burn")
        output = _output(
            context,
            arguments.get("output"),
            default_name=f"{source.stem}-captions.{'mp4' if mode == 'burn' else 'mp4'}",
        )
        subtitle_arg = arguments.get("subtitles")
        if subtitle_arg:
            subs = _resolve(context, subtitle_arg, must_exist=True)
        else:
            text = arguments.get("text")
            if not text:
                raise ToolValidationError("Provide either 'subtitles' (.srt) or 'text'.")
            info = await probe(studio.client, source)
            cues = cues_from_text(text, total_duration=info.duration)
            if not cues:
                raise ToolExecutionError("No caption text was produced.")
            subs = write_srt(output.with_suffix(".srt"), cues)

        if mode == "soft":
            await mux_subtitles(studio.client, source, output, subs)
        else:
            scale = None
            if arguments.get("scale_width") and arguments.get("scale_height"):
                scale = (int(arguments["scale_width"]), int(arguments["scale_height"]))
            await burn_subtitles(studio.client, source, output, subs, scale=scale)
        return ToolResult.success(
            f"{'Burned' if mode == 'burn' else 'Muxed'} captions -> {_relative(context, output)}.",
            data={"output": str(output), "subtitles": str(subs), "mode": mode},
        )


# --------------------------------------------------------------------------
# generation / assembly (Step B + C)
# --------------------------------------------------------------------------
class GenerateImageAssetTool(_MediaTool):
    name = "generate_image_asset"
    description = "Generate a still image asset for a scene from a text prompt."
    parameters = {
        "type": "object",
        "properties": {
            "prompt": {"type": "string", "description": "What the image should depict."},
            "output": {"type": "string", "description": "Workspace-relative image output path."},
            "provider": {"type": "string", "description": "Asset provider name (default: current)."},
            "width": {"type": "integer", "description": "Image width (default 1080)."},
            "height": {"type": "integer", "description": "Image height (default 1920)."},
        },
        "required": ["prompt"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        provider = studio.assets.get(arguments.get("provider"))
        if not provider.available:
            raise ToolExecutionError(
                f"Asset provider '{provider.name}' is not available (configure a generation service)."
            )
        output = _output(context, arguments.get("output"), default_name=f"asset-{uuid.uuid4().hex[:8]}.png")
        await provider.generate_image(
            arguments["prompt"],
            output,
            width=int(arguments.get("width", 1080)),
            height=int(arguments.get("height", 1920)),
        )
        return ToolResult.success(
            f"Generated image asset -> {_relative(context, output)}.",
            data={"output": str(output), "provider": provider.name},
        )


class TextToSpeechTool(_MediaTool):
    name = "text_to_speech"
    description = "Synthesise a voiceover audio file from text."
    parameters = {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "The text to speak."},
            "output": {"type": "string", "description": "Workspace-relative audio output path."},
            "provider": {"type": "string", "description": "TTS provider name (default: current)."},
            "voice": {"type": "string", "description": "Voice id (provider-specific)."},
            "rate": {"type": "string", "description": "Speech rate adjustment, e.g. '+10%'."},
            "volume": {"type": "string", "description": "Volume adjustment, e.g. '+0%'."},
        },
        "required": ["text"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    run_timeout = 600.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        output = _output(context, arguments.get("output"), default_name="voiceover.mp3")
        audio_dir = Path(context.workspace_root) / "outputs" / "audio"
        if arguments.get("output") is None:
            audio_dir.mkdir(parents=True, exist_ok=True)
            output = audio_dir / "voiceover.mp3"
        result = await studio.tts.synthesize(
            arguments["text"],
            output,
            provider=arguments.get("provider"),
            voice=arguments.get("voice"),
            rate=arguments.get("rate", "+0%"),
            volume=arguments.get("volume", "+0%"),
        )
        return ToolResult.success(
            f"Voiceover ({result.voice}) -> {_relative(context, output)}.",
            data=result.model_dump(),
        )


class CreateStoryboardTool(_MediaTool):
    name = "create_storyboard"
    description = "Turn a title and script into a scene-by-scene storyboard (JSON)."
    parameters = {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "Video title."},
            "script": {"type": "string", "description": "The narration script."},
            "output": {"type": "string", "description": "Workspace-relative .json output path."},
            "max_scenes": {"type": "integer", "description": "Maximum number of scenes (default 12)."},
        },
        "required": ["title", "script"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.LOW
    run_timeout = 300.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..media.storyboard import build_storyboard

        _studio(context)
        storyboard = build_storyboard(
            arguments["title"], arguments["script"], max_scenes=int(arguments.get("max_scenes", 12))
        )
        if not storyboard.scenes:
            raise ToolExecutionError("The script produced no scenes.")
        output = _output(context, arguments.get("output"), default_name=f"{_slug(arguments['title'], fallback='storyboard')}.json")
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(storyboard.model_dump(), indent=2), encoding="utf-8")
        return ToolResult.success(
            f"Storyboard with {len(storyboard.scenes)} scene(s) -> {_relative(context, output)}.",
            data={"output": str(output), "storyboard": storyboard.model_dump()},
        )


class AssembleVideoTool(_MediaTool):
    name = "assemble_video"
    description = (
        "Produce a finished MP4 from a title and script: generates visuals, adds a "
        "voiceover, merges scenes, and burns captions. Optionally uses a capability preset."
    )
    parameters = {
        "type": "object",
        "properties": {
            "title": {"type": "string", "description": "Video title."},
            "script": {"type": "string", "description": "The narration script."},
            "output": {"type": "string", "description": "Workspace-relative .mp4 output path."},
            "capability": {"type": "string", "description": "Capability preset name (e.g. youtube_shorts)."},
            "profile": {"type": "string", "description": "Export profile name (overrides the capability)."},
            "voice": {"type": "string", "description": "TTS voice id (optional)."},
            "music": {"type": "string", "description": "Workspace-relative background music (optional)."},
            "visual_style": {"type": "string", "description": "Asset provider style, e.g. title-card."},
            "burn_captions": {"type": "boolean", "description": "Burn captions (default: capability setting)."},
            "generate_visuals": {"type": "boolean", "description": "Generate visuals when none supplied (default true)."},
        },
        "required": ["title", "script"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    run_timeout = 1800.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..media.capabilities import get_capability
        from ..media.storyboard import build_storyboard

        studio = _studio(context)
        capability = None
        capability_name = arguments.get("capability")
        if capability_name:
            try:
                capability = get_capability(capability_name)
            except KeyError as exc:
                raise ToolValidationError(str(exc)) from exc

        profile = arguments.get("profile") or (capability.profile if capability else "youtube_shorts")
        visual_style = arguments.get("visual_style") or (capability.visual_style if capability else None)
        if "burn_captions" in arguments and arguments["burn_captions"] is not None:
            burn_captions = bool(arguments["burn_captions"])
        else:
            burn_captions = capability.burn_captions if capability else True

        words_per_minute = capability.words_per_minute if capability else 150.0
        storyboard = build_storyboard(arguments["title"], arguments["script"], words_per_minute=words_per_minute)
        if not storyboard.scenes:
            raise ToolExecutionError("The script produced no scenes.")

        output = _output(
            context, arguments.get("output"), default_name=f"{_slug(arguments['title'])}-{_slug(profile)}.mp4"
        )
        music = _resolve(context, arguments["music"], must_exist=True) if arguments.get("music") else None
        work = Path(context.workspace_root) / "outputs" / "videos" / f"_work_{uuid.uuid4().hex[:8]}"
        work.mkdir(parents=True, exist_ok=True)

        result = await studio.assembler.build(
            storyboard,
            output_path=output,
            work_dir=work,
            profile=profile,
            voice=arguments.get("voice"),
            music_path=music,
            visual_style=visual_style,
            burn_captions=burn_captions,
            generate_visuals=bool(arguments.get("generate_visuals", True)),
        )
        return ToolResult.success(
            f"Assembled {result.scenes} scene(s) -> {_relative(context, result.output)} "
            f"({result.duration}s). Stages: {', '.join(result.stages)}.",
            data={
                "output": result.output,
                "duration": result.duration,
                "scenes": result.scenes,
                "subtitles": result.subtitles,
                "stages": result.stages,
            },
        )


class BatchExportTool(_MediaTool):
    name = "batch_export"
    description = "Export many videos with the same profile in one batch."
    parameters = {
        "type": "object",
        "properties": {
            "inputs": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Workspace-relative input video paths.",
            },
            "profile": {"type": "string", "description": "Export profile name."},
            "output_dir": {"type": "string", "description": "Workspace-relative output directory (default outputs/videos)."},
        },
        "required": ["inputs", "profile"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    run_timeout = 1800.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        profile = arguments["profile"]
        if arguments.get("output_dir"):
            out_dir = _resolve(context, arguments["output_dir"])
        else:
            out_dir = Path(context.workspace_root) / "outputs" / "videos"
        out_dir.mkdir(parents=True, exist_ok=True)

        produced: list[dict[str, str]] = []
        failures: list[dict[str, str]] = []
        for raw in arguments["inputs"]:
            try:
                source = _resolve(context, raw, must_exist=True)
                target = out_dir / f"{source.stem}-{_slug(profile)}.mp4"
                await studio.editor.convert(source, target, profile=profile)
                produced.append({"input": raw, "output": _relative(context, target)})
            except Exception as exc:  # noqa: BLE001 - a batch records per-item failures
                failures.append({"input": raw, "error": str(exc)})
        if not produced:
            raise ToolExecutionError(
                "Batch export produced no files. "
                + (f"First error: {failures[0]['error']}" if failures else "")
            )
        summary = f"Batch exported {len(produced)} file(s) with profile '{profile}'"
        if failures:
            summary += f" ({len(failures)} failed)"
        return ToolResult.success(
            summary + ".", data={"produced": produced, "failures": failures, "profile": profile}
        )


MEDIA_TOOLS = (
    MediaStatusTool,
    ListExportProfilesTool,
    ListVideoCapabilitiesTool,
    InspectMediaTool,
    RenderStatusTool,
    ListTtsVoicesTool,
    TrimVideoTool,
    MergeVideosTool,
    CropVideoTool,
    ResizeVideoTool,
    ConvertAspectTool,
    ExtractAudioTool,
    ReplaceAudioTool,
    AddBackgroundMusicTool,
    CompressVideoTool,
    GenerateThumbnailTool,
    ExportVideoTool,
    AddTransitionTool,
    CleanAudioTool,
    GenerateSubtitlesTool,
    BurnCaptionsTool,
    GenerateImageAssetTool,
    TextToSpeechTool,
    CreateStoryboardTool,
    AssembleVideoTool,
    BatchExportTool,
)
