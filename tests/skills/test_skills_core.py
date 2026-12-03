"""Tests for the skills core: versioning, parsing, registry, selection, deps."""

from __future__ import annotations

import pytest

from core.skills import (
    DependencyKind,
    Skill,
    SkillMeta,
    SkillRegistry,
    SkillSelector,
    compare_versions,
    is_valid_version,
    parse_skill_md,
    parse_version,
    resolve_dependencies,
    split_front_matter,
    tokenize,
    unmet,
)
from core.skills.errors import SkillNotFoundError, SkillValidationError


def make_skill(skill_id: str, **kwargs) -> Skill:
    """Build an in-memory :class:`Skill` for unit tests."""
    meta = SkillMeta(
        name=skill_id,
        description=kwargs.get("description", "A test skill."),
        version=kwargs.get("version", "1.0.0"),
        tags=kwargs.get("tags", []),
        requires_tools=kwargs.get("requires_tools", []),
        provides_tools=kwargs.get("provides_tools", []),
        commands=kwargs.get("commands", []),
        python_dependencies=kwargs.get("python_dependencies", []),
        skills=kwargs.get("skills", []),
        examples=kwargs.get("examples", []),
    )
    return Skill(
        id=skill_id,
        path=f"/virtual/{skill_id}",
        meta=meta,
        instructions=kwargs.get("instructions", "Do the thing."),
    )


# --------------------------------------------------------------------------
# versioning
# --------------------------------------------------------------------------
def test_parse_version_components():
    assert parse_version("1.2.3") == (1, 2, 3, None, None)
    assert parse_version("0.1.0-alpha.1") == (0, 1, 0, "alpha.1", None)
    assert parse_version("1.0.0+build.5")[:3] == (1, 0, 0)


def test_is_valid_version():
    assert is_valid_version("1.0.0")
    assert is_valid_version("10.20.30")
    assert not is_valid_version("1.0")
    assert not is_valid_version("v1.0.0")
    assert not is_valid_version("not-a-version")


def test_compare_versions_ordering():
    assert compare_versions("1.2.3", "1.2.4") == -1
    assert compare_versions("2.0.0", "1.9.9") == 1
    assert compare_versions("1.0.0", "1.0.0") == 0
    # A prerelease sorts below the same release.
    assert compare_versions("1.0.0-alpha", "1.0.0") == -1
    assert compare_versions("1.0.0-alpha.1", "1.0.0-alpha.2") == -1


# --------------------------------------------------------------------------
# parser
# --------------------------------------------------------------------------
_DOC = """---
name: demo
description: A demonstration skill.
version: 1.2.0
tags: [demo, test]
requires_tools: [read_file]
permissions:
  tools: [read_file]
  filesystem: read
---
# Demo

Step one: read the file.
"""


def test_split_front_matter():
    front, body = split_front_matter(_DOC)
    assert front["name"] == "demo"
    assert front["tags"] == ["demo", "test"]
    assert "Step one" in body


def test_parse_skill_md():
    meta, body = parse_skill_md(_DOC)
    assert meta.name == "demo"
    assert meta.version == "1.2.0"
    assert meta.requires_tools == ["read_file"]
    assert meta.permitted_tools == ["read_file"]
    assert meta.permissions.filesystem.value == "read"
    assert body.startswith("# Demo")


def test_parse_skill_md_requires_front_matter():
    with pytest.raises(SkillValidationError):
        parse_skill_md("no front matter here")


def test_parse_skill_md_rejects_bad_version():
    with pytest.raises(SkillValidationError):
        parse_skill_md("---\nname: x\ndescription: y\nversion: '1.0'\n---\nbody")


def test_parse_skill_md_rejects_empty_name():
    with pytest.raises(SkillValidationError):
        parse_skill_md('---\nname: ""\ndescription: y\nversion: 1.0.0\n---\nbody')


def test_parse_skill_md_rejects_unknown_fields():
    with pytest.raises(SkillValidationError):
        parse_skill_md("---\nname: x\ndescription: y\nversion: 1.0.0\nbogus: 1\n---\nbody")


# --------------------------------------------------------------------------
# registry
# --------------------------------------------------------------------------
def test_registry_crud_and_lookup():
    registry = SkillRegistry()
    registry.register(make_skill("a"))
    registry.register(make_skill("b"))
    assert registry.ids() == ["a", "b"]
    assert registry.has("a")
    assert "b" in registry
    assert len(registry) == 2
    assert registry.get("a").id == "a"
    registry.unregister("a")
    assert registry.ids() == ["b"]


def test_registry_get_unknown_raises():
    registry = SkillRegistry()
    with pytest.raises(SkillNotFoundError):
        registry.get("missing")


def test_registry_subset_and_permitted_tools():
    registry = SkillRegistry()
    registry.register(make_skill("a", requires_tools=["t1", "t2"]))
    registry.register(make_skill("b", requires_tools=["t2", "t3"]))
    subset = registry.subset(["b", "z"])
    assert subset.ids() == ["b"]
    assert registry.permitted_tools(["a", "b"]) == ["t1", "t2", "t3"]


def test_registry_describe_and_summaries():
    registry = SkillRegistry()
    registry.register(make_skill("a", description="Alpha skill."))
    assert registry.describe() == "- a: Alpha skill."
    summaries = registry.summaries()
    assert summaries[0].id == "a"
    assert summaries[0].description == "Alpha skill."


# --------------------------------------------------------------------------
# selector
# --------------------------------------------------------------------------
def test_tokenize_drops_stopwords_and_short_tokens():
    tokens = tokenize("The quick brown fox and a to")
    assert "quick" in tokens
    assert "fox" in tokens
    assert "the" not in tokens
    assert "a" not in tokens


def _selector() -> SkillSelector:
    registry = SkillRegistry()
    registry.register(
        make_skill(
            "research",
            description="research documents and summarise findings",
            tags=["research", "search"],
            examples=["Research the notes in projects"],
        )
    )
    registry.register(
        make_skill("video-editing", description="edit and export video clips", tags=["video"])
    )
    return SkillSelector(registry)


def test_selector_picks_best_match():
    matches = _selector().select("Research the notes in projects and summarise")
    assert matches
    assert matches[0].skill_id == "research"
    assert matches[0].score >= 3.0
    assert "research" in matches[0].matched


def test_selector_respects_allowed_ids():
    matches = _selector().select("research video", allowed_ids=["video-editing"])
    assert matches
    assert all(m.skill_id == "video-editing" for m in matches)


def test_selector_returns_nothing_for_empty_query():
    assert _selector().select("") == []


def test_selector_min_score_threshold():
    assert _selector().select("unrelated topic", min_score=3.0) == []


# --------------------------------------------------------------------------
# dependencies
# --------------------------------------------------------------------------
def test_resolve_dependencies_all_kinds():
    skill = make_skill(
        "x",
        requires_tools=["a", "b"],
        skills=["y"],
        python_dependencies=["json", "nope-pkg"],
        commands=["ffmpeg"],
    )
    deps = resolve_dependencies(
        skill,
        tool_names=["a"],
        skill_ids=["x"],
        import_checker=lambda name: name == "json",
        command_checker=lambda cmd: False,
    )
    resolved = {(d.kind, d.name, d.satisfied) for d in deps}
    assert (DependencyKind.TOOL, "a", True) in resolved
    assert (DependencyKind.TOOL, "b", False) in resolved
    assert (DependencyKind.SKILL, "y", False) in resolved
    assert (DependencyKind.PYTHON, "json", True) in resolved
    assert (DependencyKind.PYTHON, "nope-pkg", False) in resolved
    assert (DependencyKind.COMMAND, "ffmpeg", False) in resolved
    assert len(unmet(deps)) == 4
