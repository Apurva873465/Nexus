"""Advanced video capability presets (Phase 6, Step C).

A *capability* is a named, end-to-end recipe that maps a production use-case
(YouTube Shorts, Reels, long-form, explainer, educational, faceless,
stick-figure, captions, audio cleanup, batch) onto concrete export settings,
caption/music defaults and a visual style. The media tools read these presets
so the agent (and the user) can ask for a use-case by name instead of tuning
every parameter.
"""

from __future__ import annotations

from dataclasses import dataclass

from .profiles import get_profile, profile_names


@dataclass(frozen=True)
class Capability:
    """A reusable, named video production recipe."""

    name: str
    description: str
    kind: str  # "create" | "edit"
    profile: str = "youtube_shorts"
    burn_captions: bool = True
    add_music: bool = False
    visual_style: str = "title-card"
    words_per_minute: float = 150.0
    notes: str = ""


_CAPABILITIES: dict[str, Capability] = {
    # -- created videos ---------------------------------------------------
    "youtube_shorts": Capability(
        name="youtube_shorts",
        description="Vertical short-form video for YouTube Shorts (1080x1920).",
        kind="create",
        profile="youtube_shorts",
        burn_captions=True,
    ),
    "instagram_reels": Capability(
        name="instagram_reels",
        description="Vertical Reels video for Instagram (1080x1920).",
        kind="create",
        profile="instagram_reels",
        burn_captions=True,
    ),
    "tiktok": Capability(
        name="tiktok",
        description="Vertical short video for TikTok (1080x1920).",
        kind="create",
        profile="tiktok",
        burn_captions=True,
    ),
    "long_form": Capability(
        name="long_form",
        description="Landscape long-form video for YouTube (1920x1080).",
        kind="create",
        profile="youtube_1080p",
        burn_captions=False,
        words_per_minute=140.0,
        notes="Longer scenes; captions off by default for a cinematic look.",
    ),
    "explainer": Capability(
        name="explainer",
        description="Explainer video: narrated scenes with on-screen captions.",
        kind="create",
        profile="youtube_1080p",
        burn_captions=True,
        notes="Great for 'how it works' content.",
    ),
    "educational": Capability(
        name="educational",
        description="Educational video: slower narration and captions for clarity.",
        kind="create",
        profile="youtube_1080p",
        burn_captions=True,
        words_per_minute=130.0,
    ),
    "faceless": Capability(
        name="faceless",
        description="Faceless short: no presenter, generated visuals + voiceover.",
        kind="create",
        profile="youtube_shorts",
        burn_captions=True,
        visual_style="title-card",
        notes="Pairs generated title cards with TTS narration.",
    ),
    "stick_figure": Capability(
        name="stick_figure",
        description="Stick-figure short: simple stick-figure visuals + voiceover.",
        kind="create",
        profile="youtube_shorts",
        burn_captions=True,
        visual_style="stick-figure",
    ),
    # -- operations on supplied footage -----------------------------------
    "captions": Capability(
        name="captions",
        description="Burn timed captions onto supplied footage from a script.",
        kind="edit",
        burn_captions=True,
    ),
    "audio_cleanup": Capability(
        name="audio_cleanup",
        description="Clean up the audio of supplied footage (denoise + normalise).",
        kind="edit",
        burn_captions=False,
    ),
    "batch": Capability(
        name="batch",
        description="Batch-produce many videos from one export profile.",
        kind="edit",
        burn_captions=False,
        notes="Apply the same export profile to a list of inputs.",
    ),
}


def list_capabilities() -> list[Capability]:
    """All capabilities, sorted by kind then name."""
    return sorted(_CAPABILITIES.values(), key=lambda c: (c.kind, c.name))


def capability_names() -> list[str]:
    return sorted(_CAPABILITIES)


def get_capability(name: str) -> Capability:
    """Return a capability by name (case-insensitive)."""
    key = name.strip().lower()
    if key not in _CAPABILITIES:
        raise KeyError(
            f"Unknown capability '{name}'. Available: {', '.join(capability_names())}."
        )
    return _CAPABILITIES[key]


def create_capabilities() -> list[Capability]:
    return [c for c in list_capabilities() if c.kind == "create"]


__all__ = [
    "Capability",
    "list_capabilities",
    "capability_names",
    "get_capability",
    "create_capabilities",
    "get_profile",
    "profile_names",
]
