"""Tests for the skill loader: discovery, load, validate, lifecycle, testing."""

from __future__ import annotations

from pathlib import Path

import pytest

from core.skills import SKILL_FILENAME, SkillLoader, slugify
from core.skills.errors import (
    SkillError,
    SkillInstallError,
    SkillNotFoundError,
    SkillValidationError,
)

_TOOLS_PY = '''\
from core.permissions.base import PermissionLevel
from core.tools.base import Tool, ToolResult


class EchoTool(Tool):
    name = "echo"
    description = "Echo the given text back."
    parameters = {
        "type": "object",
        "properties": {"text": {"type": "string"}},
        "required": ["text"],
    }
    permission_level = PermissionLevel.SAFE
    category = "test"

    async def run(self, arguments, context):
        return ToolResult.success(str(arguments.get("text", "")))


def register(registry):
    registry.register(EchoTool())
'''


def write_skill(
    root: Path,
    skill_id: str,
    *,
    version: str = "1.0.0",
    requires_tools: tuple[str, ...] = (),
    provides_tools: tuple[str, ...] = (),
    commands: tuple[str, ...] = (),
    python_dependencies: tuple[str, ...] = (),
    body: str = "Step one.\nStep two.",
    tools_py: str | None = None,
) -> Path:
    directory = root / skill_id
    directory.mkdir(parents=True, exist_ok=True)
    lines = [
        "---",
        f"name: {skill_id}",
        f"description: The {skill_id} skill.",
        f"version: {version}",
        "requires_tools: [" + ", ".join(requires_tools) + "]",
        "provides_tools: [" + ", ".join(provides_tools) + "]",
        "commands: [" + ", ".join(commands) + "]",
        "python_dependencies: [" + ", ".join(python_dependencies) + "]",
        "---",
        body,
    ]
    (directory / SKILL_FILENAME).write_text("\n".join(lines) + "\n", encoding="utf-8")
    if tools_py is not None:
        (directory / "tools.py").write_text(tools_py, encoding="utf-8")
    return directory


@pytest.fixture
def loader(tmp_path) -> SkillLoader:
    return SkillLoader(tmp_path / "skills")


# --------------------------------------------------------------------------
# discovery / loading
# --------------------------------------------------------------------------
def test_discover_is_recursive(loader, tmp_path):
    write_skill(tmp_path / "skills", "research")
    write_skill(tmp_path / "skills" / "custom-skills", "text-tools")
    registry = loader.discover()
    assert registry.ids() == ["research", "text-tools"]


def test_discover_skips_invalid_skills(loader, tmp_path):
    root = tmp_path / "skills"
    write_skill(root, "good")
    bad = root / "bad"
    bad.mkdir()
    (bad / SKILL_FILENAME).write_text("no front matter", encoding="utf-8")
    registry = loader.discover()
    assert registry.ids() == ["good"]


def test_load_parses_skill(loader, tmp_path):
    write_skill(tmp_path / "skills", "research", requires_tools=("read_file",))
    skill = loader.load(tmp_path / "skills" / "research")
    assert skill.id == "research"
    assert skill.permitted_tools == ["read_file"]
    assert "Step one." in skill.instructions


def test_load_missing_skill_md_raises(loader, tmp_path):
    directory = tmp_path / "skills" / "empty"
    directory.mkdir(parents=True)
    with pytest.raises(SkillValidationError):
        loader.load(directory)


# --------------------------------------------------------------------------
# validation
# --------------------------------------------------------------------------
def test_validate_ok(loader, tmp_path):
    write_skill(tmp_path / "skills", "research", requires_tools=("read_file",))
    skill = loader.load(tmp_path / "skills" / "research")
    result = loader.validate(skill, tool_names=["read_file"], skill_ids=["research"])
    assert result.ok
    assert result.errors == []


def test_validate_flags_missing_tools_py(loader, tmp_path):
    write_skill(tmp_path / "skills", "weird", provides_tools=("ghost",))
    skill = loader.load(tmp_path / "skills" / "weird")
    result = loader.validate(skill)
    assert not result.ok
    assert any("tools.py" in e for e in result.errors)


def test_validate_warns_on_unknown_tool(loader, tmp_path):
    write_skill(tmp_path / "skills", "research", requires_tools=("does_not_exist",))
    skill = loader.load(tmp_path / "skills" / "research")
    result = loader.validate(skill, tool_names=["read_file"], skill_ids=["research"])
    assert result.ok
    assert any("does_not_exist" in w for w in result.warnings)


# --------------------------------------------------------------------------
# authoring
# --------------------------------------------------------------------------
def test_create_scaffolds_skill(loader, tmp_path):
    skill = loader.create(
        "My Skill", description="Does my thing.", tags=["misc"], requires_tools=["read_file"]
    )
    assert skill.id == "my-skill"
    directory = tmp_path / "skills" / "my-skill"
    assert (directory / SKILL_FILENAME).is_file()
    assert (directory / "scripts").is_dir()
    assert (directory / "requirements.txt").is_file()
    assert skill.permitted_tools == ["read_file"]


def test_create_existing_raises(loader, tmp_path):
    loader.create("dup", description="First.")
    with pytest.raises(SkillInstallError):
        loader.create("dup", description="Second.")


def test_slugify():
    assert slugify("My Cool Skill") == "my-cool-skill"
    assert slugify("  ") == "skill"


# --------------------------------------------------------------------------
# install / update / remove
# --------------------------------------------------------------------------
def test_install_and_remove(loader, tmp_path):
    source = write_skill(tmp_path / "src", "alpha")
    skill = loader.install(source)
    assert skill.id == "alpha"
    assert (tmp_path / "skills" / "alpha" / SKILL_FILENAME).is_file()

    assert loader.remove("alpha") is True
    assert not (tmp_path / "skills" / "alpha").exists()
    with pytest.raises(SkillNotFoundError):
        loader.remove("alpha")


def test_install_existing_requires_overwrite(loader, tmp_path):
    source = write_skill(tmp_path / "src", "alpha")
    loader.install(source)
    with pytest.raises(SkillInstallError):
        loader.install(source)
    loader.install(source, overwrite=True)  # no error


def test_install_rejects_non_skill_directory(loader, tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    with pytest.raises(SkillInstallError):
        loader.install(plain)


def test_update_replaces_installed_skill(loader, tmp_path):
    loader.install(write_skill(tmp_path / "src", "alpha", version="1.0.0", body="old"))
    updated = loader.update(
        "alpha", write_skill(tmp_path / "src2", "alpha", version="2.0.0", body="new")
    )
    assert updated.version == "2.0.0"
    assert "new" in updated.instructions


def test_update_unknown_skill_raises(loader, tmp_path):
    with pytest.raises(SkillNotFoundError):
        loader.update("ghost", write_skill(tmp_path / "src", "ghost"))


# --------------------------------------------------------------------------
# testing
# --------------------------------------------------------------------------
def test_self_test_reports_checks(loader, tmp_path):
    write_skill(tmp_path / "skills", "research", requires_tools=("read_file",))
    skill = loader.load(tmp_path / "skills" / "research")
    report = loader.test(skill, tool_names=["read_file"], skill_ids=["research"])
    assert report.ok
    assert {c.name for c in report.checks} >= {"has_instructions", "valid_version", "dependencies"}


def test_self_test_detects_missing_dependency(loader, tmp_path):
    write_skill(tmp_path / "skills", "research", requires_tools=("read_file",))
    skill = loader.load(tmp_path / "skills" / "research")
    report = loader.test(skill, tool_names=[], skill_ids=[])
    assert not report.ok
    deps = next(c for c in report.checks if c.name == "dependencies")
    assert not deps.ok
    assert "read_file" in deps.detail


# --------------------------------------------------------------------------
# provided tools (executable code, gated)
# --------------------------------------------------------------------------
def test_load_provided_tools_is_gated(loader, tmp_path):
    write_skill(tmp_path / "skills", "echoer", provides_tools=("echo",), tools_py=_TOOLS_PY)
    skill = loader.load(tmp_path / "skills" / "echoer")
    with pytest.raises(SkillError):
        loader.load_provided_tools(skill)


def test_load_provided_tools_when_allowed(loader, tmp_path):
    write_skill(tmp_path / "skills", "echoer", provides_tools=("echo",), tools_py=_TOOLS_PY)
    skill = loader.load(tmp_path / "skills" / "echoer")
    tools = loader.load_provided_tools(skill, allow_code=True)
    assert [t.name for t in tools] == ["echo"]


def test_load_provided_tools_detects_mismatch(loader, tmp_path):
    write_skill(
        tmp_path / "skills",
        "echoer",
        provides_tools=("not_registered",),
        tools_py=_TOOLS_PY,
    )
    skill = loader.load(tmp_path / "skills" / "echoer")
    with pytest.raises(SkillValidationError):
        loader.load_provided_tools(skill, allow_code=True)
