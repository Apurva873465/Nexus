"""Named image export profiles (Phase 7).

A profile is a reusable encode target: a format plus an optional target box and
fit strategy. They keep the agent (and the API) from hand-tuning flags and make
"make this a YouTube thumbnail" a single, predictable operation.
"""

from __future__ import annotations

from .schemas import ImageExportProfile, ImageFormat

IMAGE_PROFILES: tuple[ImageExportProfile, ...] = (
    ImageExportProfile(
        name="png",
        description="Lossless PNG at the source size.",
        format=ImageFormat.PNG,
    ),
    ImageExportProfile(
        name="jpeg_high",
        description="High-quality JPEG (q92) at the source size.",
        format=ImageFormat.JPEG,
        quality=92,
    ),
    ImageExportProfile(
        name="jpeg_web",
        description="Web JPEG (q80) at the source size.",
        format=ImageFormat.JPEG,
        quality=80,
    ),
    ImageExportProfile(
        name="webp_quality",
        description="WebP (q85) at the source size.",
        format=ImageFormat.WEBP,
        quality=85,
    ),
    ImageExportProfile(
        name="webp_lossless",
        description="Lossless WebP at the source size.",
        format=ImageFormat.WEBP,
        quality=100,
    ),
    ImageExportProfile(
        name="instagram_square",
        description="Instagram square post (1080x1080).",
        format=ImageFormat.JPEG,
        quality=90,
        target_width=1080,
        target_height=1080,
        fit="cover",
    ),
    ImageExportProfile(
        name="instagram_portrait",
        description="Instagram portrait post (1080x1350).",
        format=ImageFormat.JPEG,
        quality=90,
        target_width=1080,
        target_height=1350,
        fit="cover",
    ),
    ImageExportProfile(
        name="story_vertical",
        description="Vertical story/Reels cover (1080x1920).",
        format=ImageFormat.JPEG,
        quality=90,
        target_width=1080,
        target_height=1920,
        fit="cover",
    ),
    ImageExportProfile(
        name="youtube_thumbnail",
        description="YouTube thumbnail (1280x720).",
        format=ImageFormat.JPEG,
        quality=88,
        target_width=1280,
        target_height=720,
        fit="cover",
    ),
    ImageExportProfile(
        name="og_image",
        description="Open Graph share image (1200x630) on white.",
        format=ImageFormat.JPEG,
        quality=90,
        target_width=1200,
        target_height=630,
        fit="contain",
    ),
    ImageExportProfile(
        name="twitter_post",
        description="Wide social card (1600x900).",
        format=ImageFormat.JPEG,
        quality=88,
        target_width=1600,
        target_height=900,
        fit="cover",
    ),
    ImageExportProfile(
        name="favicon",
        description="Square icon (512x512) PNG with padding.",
        format=ImageFormat.PNG,
        target_width=512,
        target_height=512,
        fit="contain",
    ),
    ImageExportProfile(
        name="avatar",
        description="Square avatar (512x512) PNG.",
        format=ImageFormat.PNG,
        target_width=512,
        target_height=512,
        fit="cover",
    ),
    ImageExportProfile(
        name="product_square",
        description="Product image on white (2000x2000).",
        format=ImageFormat.JPEG,
        quality=92,
        target_width=2000,
        target_height=2000,
        fit="contain",
        background="#FFFFFF",
    ),
    ImageExportProfile(
        name="wallpaper_4k",
        description="UHD wallpaper (3840x2160).",
        format=ImageFormat.JPEG,
        quality=90,
        target_width=3840,
        target_height=2160,
        fit="cover",
    ),
)


def list_profiles() -> list[ImageExportProfile]:
    """All profiles, in declaration order."""
    return list(IMAGE_PROFILES)


def profile_names() -> list[str]:
    """Just the profile names."""
    return [p.name for p in IMAGE_PROFILES]


def get_profile(name: str) -> ImageExportProfile:
    """Look up a profile by name, raising ``KeyError`` when unknown."""
    for profile in IMAGE_PROFILES:
        if profile.name == name:
            return profile
    raise KeyError(f"Unknown image profile '{name}'. Known: {', '.join(profile_names())}")
