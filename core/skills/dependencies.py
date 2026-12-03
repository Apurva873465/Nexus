"""Skill dependency resolution.

A skill declares four kinds of dependencies in its front-matter:

- ``requires_tools``  -> Nexus tools that must be registered,
- ``skills``          -> other skills that must be present,
- ``python_dependencies`` -> importable Python distributions,
- ``commands``        -> external binaries available on ``PATH``.

This module resolves each declaration to a :class:`SkillDependency` with a
``satisfied`` flag so the API and the agent can explain what is missing.
"""

from __future__ import annotations

import importlib.util
import shutil
from collections.abc import Callable, Iterable

from .schemas import DependencyKind, Skill, SkillDependency


def _module_available(name: str) -> bool:
    candidate = name.strip()
    if not candidate:
        return False
    for probe in {candidate, candidate.replace("-", "_")}:
        try:
            if importlib.util.find_spec(probe) is not None:
                return True
        except (ImportError, ValueError):
            continue
    return False


def resolve_dependencies(
    skill: Skill,
    *,
    tool_names: Iterable[str],
    skill_ids: Iterable[str],
    import_checker: Callable[[str], bool] | None = None,
    command_checker: Callable[[str], bool] | None = None,
) -> list[SkillDependency]:
    """Resolve every declared dependency of *skill* to a :class:`SkillDependency`."""
    tools = set(tool_names)
    skills = set(skill_ids) - {skill.id}
    check_import = import_checker or _module_available
    check_command = command_checker or (lambda cmd: shutil.which(cmd) is not None)

    resolved: list[SkillDependency] = []

    for name in skill.meta.requires_tools:
        present = name in tools
        resolved.append(
            SkillDependency(
                kind=DependencyKind.TOOL,
                name=name,
                satisfied=present,
                detail="" if present else f"tool '{name}' is not registered",
            )
        )
    for name in skill.meta.skills:
        present = name in skills
        resolved.append(
            SkillDependency(
                kind=DependencyKind.SKILL,
                name=name,
                satisfied=present,
                detail="" if present else f"skill '{name}' is not installed",
            )
        )
    for name in skill.meta.python_dependencies:
        present = check_import(name)
        resolved.append(
            SkillDependency(
                kind=DependencyKind.PYTHON,
                name=name,
                satisfied=present,
                detail="" if present else f"python package '{name}' is not importable",
            )
        )
    for name in skill.meta.commands:
        present = check_command(name)
        resolved.append(
            SkillDependency(
                kind=DependencyKind.COMMAND,
                name=name,
                satisfied=present,
                detail="" if present else f"command '{name}' was not found on PATH",
            )
        )
    return resolved


def unmet(dependencies: Iterable[SkillDependency]) -> list[SkillDependency]:
    """Return the subset of *dependencies* that are not satisfied."""
    return [dep for dep in dependencies if not dep.satisfied]
