"""Reusable export profiles for the media studio (Phase 6).

Each profile is a named encode target (resolution, frame rate, codecs, CRF)
covering the Phase 6 capability set: YouTube Shorts, Reels, long-form videos,
square social clips and lightweight previews.
"""

from __future__ import annotations

from .schemas import ExportProfile

_PROFILES: dict[str, ExportProfile] = {
    "youtube_shorts": ExportProfile(
        name="youtube_shorts",
        description="YouTube Shorts / vertical short-form (1080x1920, 30fps).",
        width=1080,
        height=1920,
        fps=30,
        crf=21,
        preset="medium",
        aspect="9:16",
    ),
    "instagram_reels": ExportProfile(
        name="instagram_reels",
        description="Instagram Reels (1080x1920, 30fps).",
        width=1080,
        height=1920,
        fps=30,
        crf=22,
        aspect="9:16",
    ),
    "tiktok": ExportProfile(
        name="tiktok",
        description="TikTok vertical video (1080x1920, 30fps).",
        width=1080,
        height=1920,
        fps=30,
        crf=22,
        aspect="9:16",
    ),
    "youtube_1080p": ExportProfile(
        name="youtube_1080p",
        description="Long-form YouTube (1920x1080, 30fps).",
        width=1920,
        height=1080,
        fps=30,
        crf=21,
        aspect="16:9",
    ),
    "youtube_720p": ExportProfile(
        name="youtube_720p",
        description="Compact long-form YouTube (1280x720, 30fps).",
        width=1280,
        height=720,
        fps=30,
        crf=23,
        aspect="16:9",
    ),
    "square_1080": ExportProfile(
        name="square_1080",
        description="Square social post (1080x1080, 30fps).",
        width=1080,
        height=1080,
        fps=30,
        crf=22,
        aspect="1:1",
    ),
    "portrait_1080": ExportProfile(
        name="portrait_1080",
        description="Portrait social (1080x1350, 30fps).",
        width=1080,
        height=1350,
        fps=30,
        crf=22,
        aspect="4:5",
    ),
    "preview_480p": ExportProfile(
        name="preview_480p",
        description="Lightweight preview (854x480, 24fps).",
        width=854,
        height=480,
        fps=24,
        crf=28,
        preset="veryfast",
        aspect="16:9",
    ),
}


def list_profiles() -> list[ExportProfile]:
    """All available export profiles (sorted by name)."""
    return [_PROFILES[name] for name in sorted(_PROFILES)]


def get_profile(name: str) -> ExportProfile:
    """Return a profile by name (case-insensitive)."""
    key = name.strip().lower()
    if key not in _PROFILES:
        raise KeyError(
            f"Unknown export profile '{name}'. Available: {', '.join(sorted(_PROFILES))}."
        )
    return _PROFILES[key]


def profile_names() -> list[str]:
    return sorted(_PROFILES)
