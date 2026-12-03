"""Phase 6: storyboard planning, export profiles and capability presets."""

from __future__ import annotations

import pytest

from core.media import (
    build_storyboard,
    capability_names,
    create_capabilities,
    get_capability,
    get_profile,
    list_capabilities,
    list_profiles,
    plan_scenes,
    profile_names,
)


# -- storyboard ------------------------------------------------------------
def test_plan_scenes_splits_script() -> None:
    script = "Intro line one. Another thought here.\n\nSecond paragraph with more detail."
    scenes = plan_scenes(script, max_scenes=12)
    assert scenes
    assert [s.index for s in scenes] == list(range(len(scenes)))
    assert all(s.duration >= 2.5 for s in scenes)
    assert all(s.visual_prompt for s in scenes)


def test_plan_scenes_caps_count() -> None:
    script = " ".join(f"Sentence number {i}." for i in range(30))
    scenes = plan_scenes(script, max_scenes=5)
    assert len(scenes) == 5


def test_build_storyboard_total_duration() -> None:
    board = build_storyboard("Title", "One. Two. Three.")
    assert board.title == "Title"
    assert board.scenes
    assert board.total_duration > 0


def test_plan_scenes_empty() -> None:
    assert plan_scenes("   ") == []


# -- export profiles -------------------------------------------------------
def test_list_profiles() -> None:
    profiles = list_profiles()
    assert len(profiles) == 8
    assert {p.name for p in profiles} == set(profile_names())


def test_get_profile_case_insensitive() -> None:
    profile = get_profile("YouTube_Shorts")
    assert profile.name == "youtube_shorts"
    assert (profile.width, profile.height) == (1080, 1920)


def test_get_profile_unknown() -> None:
    with pytest.raises(KeyError):
        get_profile("nonexistent")


# -- capabilities ----------------------------------------------------------
def test_list_capabilities_kinds() -> None:
    caps = list_capabilities()
    assert len(caps) == 11
    kinds = {c.kind for c in caps}
    assert kinds == {"create", "edit"}


def test_capability_names_and_get() -> None:
    names = capability_names()
    assert "youtube_shorts" in names and "tiktok" in names
    cap = get_capability("YOUTUBE_SHORTS")
    assert cap.profile == "youtube_shorts"
    assert cap.burn_captions is True


def test_get_capability_unknown() -> None:
    with pytest.raises(KeyError):
        get_capability("ghost")


def test_create_capabilities_subset() -> None:
    creating = create_capabilities()
    assert creating and all(c.kind == "create" for c in creating)
    assert len(creating) < len(list_capabilities())


def test_stick_figure_capability_uses_visual_style() -> None:
    cap = get_capability("stick_figure")
    assert cap.visual_style == "stick-figure"
