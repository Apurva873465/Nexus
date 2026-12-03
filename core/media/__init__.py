"""Video and media studio (Phase 6).

A lightweight, dependency-free media engine built on the local FFmpeg/ffprobe
binaries. It provides:

* :class:`FFmpegClient` — locate and invoke FFmpeg/ffprobe safely;
* :func:`probe` — structured metadata inspection;
* :class:`MediaEditor` — trim/merge/crop/resize/aspect/audio/music/compress/
  thumbnail/transition/profile-export operations;
* subtitle generation and rendering (burn or soft mux);
* :class:`RenderManager` — background renders with live progress;
* TTS + asset-generation provider interfaces;
* storyboard planning and automated :class:`VideoAssembler` assembly.

Nothing here shells out through a string: FFmpeg is always invoked with an
argv list, so paths and user text can never be interpreted by a shell.
"""

from __future__ import annotations

from .assemble import AssemblyResult, VideoAssembler
from .assets import (
    AssetManager,
    AssetProvider,
    ComfyUIProvider,
    StickFigureProvider,
    TitleCardProvider,
    find_system_font,
)
from .capabilities import (
    Capability,
    capability_names,
    create_capabilities,
    get_capability,
    list_capabilities,
)
from .errors import (
    AssetGenerationError,
    FFmpegError,
    FFmpegNotFoundError,
    MediaError,
    MediaProbeError,
    RenderError,
    TTSUnavailableError,
    UnsupportedMediaError,
)
from .ffmpeg import FFmpegClient, ProcessResult, escape_filter_path
from .operations import MediaEditor
from .probe import parse_probe, probe
from .profiles import get_profile, list_profiles, profile_names
from .render import RenderManager, RenderWork
from .schemas import (
    ExportProfile,
    FormatInfo,
    MediaInfo,
    MediaKind,
    RenderJob,
    RenderStatus,
    ScenePlan,
    StreamInfo,
    Storyboard,
    SubtitleCue,
    TTSResult,
    Voice,
)
from .storyboard import build_storyboard, plan_scenes
from .studio import MediaStudio
from .subtitles import (
    burn_subtitles,
    cues_from_text,
    cues_to_srt,
    cues_to_vtt,
    parse_srt,
    split_text,
    write_srt,
)
from .tts import EdgeTTSProvider, TTSManager, TTSProvider

__all__ = [
    # engine
    "FFmpegClient",
    "ProcessResult",
    "escape_filter_path",
    "probe",
    "parse_probe",
    # schemas
    "MediaKind",
    "MediaInfo",
    "StreamInfo",
    "FormatInfo",
    "ExportProfile",
    "RenderJob",
    "RenderStatus",
    "SubtitleCue",
    "Voice",
    "TTSResult",
    "ScenePlan",
    "Storyboard",
    # editing
    "MediaEditor",
    # profiles
    "list_profiles",
    "get_profile",
    "profile_names",
    # subtitles
    "split_text",
    "cues_from_text",
    "cues_to_srt",
    "cues_to_vtt",
    "parse_srt",
    "write_srt",
    "burn_subtitles",
    # render
    "RenderManager",
    "RenderWork",
    # tts
    "TTSProvider",
    "EdgeTTSProvider",
    "TTSManager",
    # assets
    "AssetProvider",
    "TitleCardProvider",
    "StickFigureProvider",
    "ComfyUIProvider",
    "AssetManager",
    "find_system_font",
    # capabilities (Step C)
    "Capability",
    "list_capabilities",
    "capability_names",
    "get_capability",
    "create_capabilities",
    # storyboard / assembly
    "plan_scenes",
    "build_storyboard",
    "VideoAssembler",
    "AssemblyResult",
    # studio bundle
    "MediaStudio",
    # errors
    "MediaError",
    "FFmpegError",
    "FFmpegNotFoundError",
    "MediaProbeError",
    "UnsupportedMediaError",
    "RenderError",
    "TTSUnavailableError",
    "AssetGenerationError",
]
