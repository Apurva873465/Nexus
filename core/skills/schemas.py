"""Schemas for the universal skills system.

A *skill* is a ``SKILL.md`` package: YAML front-matter describing the skill
(name, version, dependencies, permissions) plus a Markdown body containing the
instructions the agent reads when the skill is active.

Skills are declarative by default. They may also *provide* tools (executable
code in the skill's ``tools.py``); loading that code is opt-in and gated at the
API/agent level because it runs in-process.
"""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class FilesystemAccess(str, Enum):
    """How much of the filesystem a skill is allowed to touch."""

    NONE = "none"          # no filesystem access at all
    READ = "read"          # read-only, inside the workspace
    WORKSPACE = "workspace"  # read/write inside the workspace only


class SkillPermissions(BaseModel):
    """Permissions a skill declares for itself.

    The skill's instructions may only ever *restrict* the tools the agent may
    call — they can never expand access beyond the global permission policy.
    """

    model_config = ConfigDict(extra="forbid")

    tools: list[str] = Field(default_factory=list)
    filesystem: FilesystemAccess = FilesystemAccess.WORKSPACE
    network: bool = False

    def effective_tools(self, requires_tools: list[str]) -> list[str]:
        """Explicit ``tools`` if given, else fall back to ``requires_tools``."""
        return list(self.tools) if self.tools else list(requires_tools)


class SkillMeta(BaseModel):
    """Parsed YAML front-matter of a ``SKILL.md``."""

    model_config = ConfigDict(extra="forbid")

    name: str
    description: str
    version: str = "0.1.0"
    author: str = ""
    tags: list[str] = Field(default_factory=list)
    requires_tools: list[str] = Field(default_factory=list)
    provides_tools: list[str] = Field(default_factory=list)
    python_dependencies: list[str] = Field(default_factory=list)
    commands: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    permissions: SkillPermissions = Field(default_factory=SkillPermissions)
    examples: list[str] = Field(default_factory=list)

    @property
    def permitted_tools(self) -> list[str]:
        return self.permissions.effective_tools(self.requires_tools)


class Skill(BaseModel):
    """A fully loaded skill."""

    model_config = ConfigDict(extra="forbid")

    id: str
    path: str
    meta: SkillMeta
    instructions: str = ""
    source: str = "local"          # "local" (in the skills tree) | "installed"

    @property
    def name(self) -> str:
        return self.meta.name

    @property
    def version(self) -> str:
        return self.meta.version

    @property
    def permitted_tools(self) -> list[str]:
        return self.meta.permitted_tools

    def summary(self) -> "SkillSummary":
        return SkillSummary(
            id=self.id,
            name=self.meta.name,
            description=self.meta.description,
            version=self.meta.version,
            author=self.meta.author,
            tags=list(self.meta.tags),
            requires_tools=list(self.meta.requires_tools),
            provides_tools=list(self.meta.provides_tools),
            permission_tools=self.meta.permitted_tools,
            path=self.path,
        )


class SkillSummary(BaseModel):
    """Compact skill description used by listings and the agent prompt."""

    id: str
    name: str
    description: str
    version: str
    author: str = ""
    tags: list[str] = Field(default_factory=list)
    requires_tools: list[str] = Field(default_factory=list)
    provides_tools: list[str] = Field(default_factory=list)
    permission_tools: list[str] = Field(default_factory=list)
    path: str = ""


class DependencyKind(str, Enum):
    TOOL = "tool"          # a Nexus tool that must be registered
    SKILL = "skill"        # another skill that must be present
    PYTHON = "python"      # an importable Python distribution/module
    COMMAND = "command"    # an external binary on PATH (e.g. ffmpeg)


class SkillDependency(BaseModel):
    """One resolved dependency of a skill."""

    kind: DependencyKind
    name: str
    satisfied: bool
    detail: str = ""


class SkillValidation(BaseModel):
    """Result of validating a single skill."""

    skill_id: str
    ok: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class SkillCheck(BaseModel):
    """A single named check inside a :class:`SkillTestReport`."""

    name: str
    ok: bool
    detail: str = ""


class SkillTestReport(BaseModel):
    """Result of running a skill's self-test/validation."""

    skill_id: str
    ok: bool
    checks: list[SkillCheck] = Field(default_factory=list)


class SkillMatch(BaseModel):
    """A skill selected for a task, with the reason it matched."""

    skill_id: str
    name: str
    score: float
    reason: str = ""
    matched: list[str] = Field(default_factory=list)
