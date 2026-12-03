"""Image capability presets (Phase 7).

A capability is a named, opinionated recipe for a common image job ("make a
poster", "cut out the subject", "enhance this photo"). It bundles the export
profile, target size, background and any enhancement/removal flags so the agent
can satisfy a whole workflow with one call.
"""

from __future__ import annotations

from .schemas import ImageCapability

IMAGE_CAPABILITIES: tuple[ImageCapability, ...] = (
    ImageCapability(
        name="poster",
        description="A bold vertical poster or flyer.",
        kind="create",
        profile="png",
        width=1080,
        height=1620,
        prompt_style="bold typographic poster, strong focal point, high contrast",
        notes="Compose with a clear headline area in the upper third.",
    ),
    ImageCapability(
        name="logo",
        description="A crisp logo mark on a clean background.",
        kind="create",
        profile="png",
        width=1024,
        height=1024,
        background="#FFFFFF",
        prompt_style="minimal vector logo mark, flat, centred",
        notes="Generate on a plain background so it can be cut out.",
    ),
    ImageCapability(
        name="social-graphic",
        description="A square social media graphic.",
        kind="create",
        profile="instagram_square",
        width=1080,
        height=1080,
        prompt_style="clean social media graphic, generous margins",
    ),
    ImageCapability(
        name="product-image",
        description="A studio product shot on white.",
        kind="create",
        profile="product_square",
        width=2000,
        height=2000,
        background="#FFFFFF",
        prompt_style="studio product photography, soft shadows, white seamless background",
    ),
    ImageCapability(
        name="wallpaper",
        description="A wide 4K wallpaper.",
        kind="create",
        profile="wallpaper_4k",
        width=3840,
        height=2160,
        prompt_style="detailed scenic wallpaper, cinematic lighting",
    ),
    ImageCapability(
        name="thumbnail",
        description="A clickable YouTube thumbnail from an existing image.",
        kind="edit",
        profile="youtube_thumbnail",
        width=1280,
        height=720,
        enhance=True,
        notes="Crop to 16:9 and boost contrast for legibility.",
    ),
    ImageCapability(
        name="illustration",
        description="A digital illustration.",
        kind="create",
        profile="png",
        width=1024,
        height=1024,
        prompt_style="digital illustration, clean linework, vibrant palette",
    ),
    ImageCapability(
        name="background-removal",
        description="Cut the subject out onto transparency.",
        kind="edit",
        profile="png",
        width=1024,
        height=1024,
        remove_background=True,
        notes="Output is PNG with an alpha channel.",
    ),
    ImageCapability(
        name="photo-enhancement",
        description="Improve a photo's brightness, contrast and sharpness.",
        kind="edit",
        profile="png",
        width=0,
        height=0,
        enhance=True,
    ),
    ImageCapability(
        name="image-edit",
        description="General-purpose edit and re-export.",
        kind="edit",
        profile="png",
        width=0,
        height=0,
    ),
)


def list_capabilities() -> list[ImageCapability]:
    """All capabilities, in declaration order."""
    return list(IMAGE_CAPABILITIES)


def capability_names() -> list[str]:
    return [c.name for c in IMAGE_CAPABILITIES]


def get_capability(name: str) -> ImageCapability:
    for capability in IMAGE_CAPABILITIES:
        if capability.name == name:
            return capability
    raise KeyError(
        f"Unknown image capability '{name}'. Known: {', '.join(capability_names())}"
    )


def create_capabilities() -> list[ImageCapability]:
    """Only the generating (``create``) capabilities."""
    return [c for c in IMAGE_CAPABILITIES if c.kind == "create"]


def edit_capabilities() -> list[ImageCapability]:
    """Only the editing (``edit``) capabilities."""
    return [c for c in IMAGE_CAPABILITIES if c.kind == "edit"]
