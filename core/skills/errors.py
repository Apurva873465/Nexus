"""Skill-related errors.

Kept separate from tool/provider errors so the skills engine can distinguish
"the SKILL.md is malformed" from "the filesystem operation failed" and surface
a precise reason to the API and the agent.
"""

from __future__ import annotations


class SkillError(Exception):
    """Base class for all skill errors."""

    def __init__(self, message: str, *, skill: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.skill = skill


class SkillValidationError(SkillError):
    """Raised when a skill definition is structurally invalid."""


class SkillNotFoundError(SkillError):
    """Raised when a requested skill id is unknown."""


class SkillInstallError(SkillError):
    """Raised when installing/updating/removing a skill fails."""


class SkillDependencyError(SkillError):
    """Raised when a skill's declared dependencies cannot be satisfied."""
