"""Phase 7: image export profiles and capability presets."""

from __future__ import annotations

import pytest

from core.images import (
    IMAGE_PROFILES,
    capability_names,
    create_capabilities,
    edit_capabilities,
    get_capability,
    get_profile,
    list_capabilities,
    list_profiles,
    profile_names,
)


# -- export profiles -------------------------------------------------------
def test_list_profiles() -> None:
    profiles = list_profiles()
    assert len(profiles) == len(IMAGE_PROFILES) == 15
    assert {p.name for p in profiles} == set(profile_names())


def test_get_profile_known() -> None:
    profile = get_profile("youtube_thumbnail")
    assert profile.format.value == "jpeg"
    assert (profile.target_width, profile.target_height) == (1280, 720)
    assert profile.fit == "cover"


def test_get_profile_unknown() -> None:
    with pytest.raises(KeyError):
        get_profile("nope")


# -- capabilities ----------------------------------------------------------
def test_list_capabilities_kinds() -> None:
    caps = list_capabilities()
    assert len(caps) == 10
    assert {c.kind for c in caps} == {"create", "edit"}


def test_capability_names_and_get() -> None:
    names = capability_names()
    assert "poster" in names and "background-removal" in names
    cap = get_capability("poster")
    assert cap.kind == "create"
    assert cap.profile == "png"


def test_get_capability_unknown() -> None:
    with pytest.raises(KeyError):
        get_capability("ghost")


def test_create_and_edit_subsets_partition() -> None:
    creating = create_capabilities()
    editing = edit_capabilities()
    assert creating and all(c.kind == "create" for c in creating)
    assert editing and all(c.kind == "edit" for c in editing)
    assert len(creating) + len(editing) == len(list_capabilities())
