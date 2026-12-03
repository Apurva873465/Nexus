"""Skill filesystem engine: discovery, loading, install/remove/update,
authoring and validation.

The loader owns the ``skills/`` tree. It never executes skill code unless the
caller explicitly opts in via :meth:`load_provided_tools` (``allow_code=True``),
because a skill's ``tools.py`` is arbitrary Python running in-process.
"""

from __future__ import annotations

import importlib.util
import logging
import re
import shutil
import uuid
from pathlib import Path
from typing import Any

from ..tools.registry import ToolRegistry
from .dependencies import resolve_dependencies, unmet
from .errors import (
    SkillError,
    SkillInstallError,
    SkillNotFoundError,
    SkillValidationError,
)
from .parser import parse_skill_md
from .registry import SkillRegistry
from .schemas import (
    Skill,
    SkillCheck,
    SkillTestReport,
    SkillValidation,
)
from .versioning import is_valid_version

SKILL_FILENAME = "SKILL.md"
TOOLS_FILENAME = "tools.py"

_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")

_TEMPLATE = """---
name: {name}
description: {description}
version: {version}
author: {author}
tags: [{tags}]
requires_tools: [{requires_tools}]
provides_tools: []
python_dependencies: []
commands: []
skills: []
permissions:
  tools: [{requires_tools}]
  filesystem: workspace
  network: false
examples: []
---

# {title}

Describe, step by step, how Nexus should perform tasks with this skill.

1. First step.
2. Second step.

## Notes

- Add any constraints, expected inputs/outputs or edge cases here.
"""

_REQUIREMENTS = "# Skill-specific Python dependencies (one per line).\n"


def slugify(value: str) -> str:
    """Turn *value* into a lowercase, hyphenated skill id."""
    slug = re.sub(r"[^a-z0-9]+", "-", value.strip().lower()).strip("-")
    return slug or "skill"


class SkillLoader:
    """Loads and manages skills under a root directory."""

    def __init__(self, root: Path | str, *, logger: logging.Logger | None = None) -> None:
        self.root = Path(root)
        self.logger = logger or logging.getLogger("nexus.skills")

    # -- discovery --------------------------------------------------------
    def discover(self) -> SkillRegistry:
        """Recursively scan the skills root and return a registry of valid skills.

        Any directory containing a ``SKILL.md`` is treated as a skill, so skills
        may live at the top level or inside a category folder (e.g.
        ``skills/custom-skills/text-tools``). The skill id is the directory name.
        """
        registry = SkillRegistry()
        if not self.root.exists():
            return registry
        for md_file in sorted(self.root.rglob(SKILL_FILENAME)):
            skill_dir = md_file.parent
            if skill_dir == self.root:
                continue
            try:
                registry.register(self.load(skill_dir))
            except SkillError as exc:
                self.logger.warning("Skipping skill at %s: %s", skill_dir, exc.message)
        return registry

    def load(self, skill_dir: Path | str) -> Skill:
        """Load and parse a single skill directory."""
        path = Path(skill_dir).resolve()
        md_file = path / SKILL_FILENAME
        if not md_file.is_file():
            raise SkillValidationError(f"No {SKILL_FILENAME} in {path}.", skill=path.name)
        try:
            text = md_file.read_text(encoding="utf-8")
        except OSError as exc:
            raise SkillValidationError(f"Could not read {md_file}: {exc}", skill=path.name) from exc
        meta, instructions = parse_skill_md(text)
        return Skill(id=path.name, path=str(path), meta=meta, instructions=instructions)

    # -- validation -------------------------------------------------------
    def validate(
        self,
        skill: Skill,
        *,
        tool_names: list[str] | None = None,
        skill_ids: list[str] | None = None,
    ) -> SkillValidation:
        """Structural validation of *skill* (does not run any skill code)."""
        errors: list[str] = []
        warnings: list[str] = []

        if not is_valid_version(skill.meta.version):
            errors.append(f"Invalid version: {skill.meta.version!r}.")
        if not skill.instructions.strip():
            warnings.append("Skill has no instructions body.")
        if skill.meta.provides_tools and not (Path(skill.path) / TOOLS_FILENAME).is_file():
            errors.append(
                f"Declares provides_tools {skill.meta.provides_tools} but no {TOOLS_FILENAME} exists."
            )
        if skill_id := skill.meta.name:
            if not _SLUG.match(skill_id):
                warnings.append(
                    f"Skill name '{skill_id}' is not a lowercase-hyphen slug (recommended)."
                )

        known_tools = set(tool_names) if tool_names is not None else None
        for tool in skill.permitted_tools:
            if known_tools is not None and tool not in known_tools and tool not in set(skill.meta.provides_tools):
                warnings.append(f"Permitted tool '{tool}' is not registered in the agent.")

        return SkillValidation(skill_id=skill.id, ok=not errors, errors=errors, warnings=warnings)

    # -- authoring --------------------------------------------------------
    def create(
        self,
        name: str,
        *,
        description: str,
        author: str = "Nexus",
        version: str = "1.0.0",
        tags: list[str] | None = None,
        requires_tools: list[str] | None = None,
        instructions: str | None = None,
    ) -> Skill:
        """Scaffold a new custom skill under the skills root."""
        skill_id = slugify(name)
        if not _SLUG.match(skill_id):
            raise SkillInstallError(f"Invalid skill name '{name}'.")
        target = self._resolve(skill_id)
        if target.exists():
            raise SkillInstallError(f"Skill '{skill_id}' already exists.", skill=skill_id)

        requires = list(requires_tools or [])
        body = _TEMPLATE.format(
            name=skill_id,
            description=description.strip(),
            version=version,
            author=author,
            tags=", ".join(tags or []),
            requires_tools=", ".join(requires),
            title=skill_id.replace("-", " ").title(),
        )
        if instructions:
            body = body.rstrip() + "\n\n" + instructions.strip() + "\n"

        target.mkdir(parents=True, exist_ok=False)
        for sub in ("scripts", "references", "assets"):
            (target / sub).mkdir()
        (target / SKILL_FILENAME).write_text(body, encoding="utf-8")
        (target / "requirements.txt").write_text(_REQUIREMENTS, encoding="utf-8")
        self.logger.info("Created skill '%s' at %s", skill_id, target)
        return self.load(target)

    # -- install / update / remove ---------------------------------------
    def install(self, source: Path | str, *, overwrite: bool = False) -> Skill:
        """Install a skill from a local source directory into the skills root."""
        src = Path(source).resolve()
        if not src.is_dir() or not (src / SKILL_FILENAME).is_file():
            raise SkillInstallError(
                f"Source '{source}' is not a skill directory (missing {SKILL_FILENAME})."
            )
        # Parse first so we never install a broken skill.
        meta, _ = parse_skill_md((src / SKILL_FILENAME).read_text(encoding="utf-8"))
        existing = self._locate(src.name)
        if existing is not None and not overwrite:
            raise SkillInstallError(f"Skill '{src.name}' is already installed.", skill=src.name)
        if existing is not None:
            self._remove_tree(existing)
        destination = self._resolve(src.name)
        try:
            shutil.copytree(src, destination)
        except OSError as exc:
            raise SkillInstallError(f"Could not install '{src.name}': {exc}", skill=src.name) from exc
        self.logger.info("Installed skill '%s' -> %s", meta.name, destination)
        return self.load(destination)

    def update(self, skill_id: str, source: Path | str) -> Skill:
        """Replace an installed skill with a newer version from *source*."""
        existing = self._locate(skill_id)
        if existing is None:
            raise SkillNotFoundError(f"Skill '{skill_id}' is not installed.", skill=skill_id)
        src = Path(source).resolve()
        if not src.is_dir() or not (src / SKILL_FILENAME).is_file():
            raise SkillInstallError(
                f"Source '{source}' is not a skill directory (missing {SKILL_FILENAME}).",
                skill=skill_id,
            )
        try:
            parse_skill_md((src / SKILL_FILENAME).read_text(encoding="utf-8"))
        except (OSError, SkillError) as exc:
            if isinstance(exc, SkillError):
                raise
            raise SkillInstallError(f"Could not read source for '{skill_id}': {exc}", skill=skill_id) from exc

        staging = existing.parent / f".update-{skill_id}-{uuid.uuid4().hex[:8]}"
        try:
            shutil.copytree(src, staging)
        except OSError as exc:
            shutil.rmtree(staging, ignore_errors=True)
            raise SkillInstallError(f"Could not stage update for '{skill_id}': {exc}", skill=skill_id) from exc
        self._remove_tree(existing)
        try:
            staging.rename(existing)
        except OSError as exc:
            raise SkillInstallError(f"Could not finalise update for '{skill_id}': {exc}", skill=skill_id) from exc
        self.logger.info("Updated skill '%s'", skill_id)
        return self.load(existing)

    def remove(self, skill_id: str) -> bool:
        """Remove a skill directory from the skills root."""
        target = self._locate(skill_id)
        if target is None:
            raise SkillNotFoundError(f"Skill '{skill_id}' is not installed.", skill=skill_id)
        self._remove_tree(target)
        self.logger.info("Removed skill '%s'", skill_id)
        return True

    # -- testing ----------------------------------------------------------
    def test(
        self,
        skill: Skill,
        *,
        tool_names: list[str] | None = None,
        skill_ids: list[str] | None = None,
        import_checker: Any = None,
        command_checker: Any = None,
    ) -> SkillTestReport:
        """Run the skill's checks: structure, dependencies and tool resolvability."""
        checks: list[SkillCheck] = []

        checks.append(
            SkillCheck(
                name="has_instructions",
                ok=bool(skill.instructions.strip()),
                detail="non-empty" if skill.instructions.strip() else "instructions body is empty",
            )
        )
        checks.append(
            SkillCheck(
                name="valid_version",
                ok=is_valid_version(skill.meta.version),
                detail=skill.meta.version,
            )
        )

        deps = resolve_dependencies(
            skill,
            tool_names=tool_names or [],
            skill_ids=skill_ids or [],
            import_checker=import_checker,
            command_checker=command_checker,
        )
        missing = unmet(deps)
        checks.append(
            SkillCheck(
                name="dependencies",
                ok=not missing,
                detail="all satisfied"
                if not missing
                else "missing: " + ", ".join(f"{d.kind.value}:{d.name}" for d in missing),
            )
        )

        if tool_names is not None:
            provided = set(skill.meta.provides_tools)
            unknown = [t for t in skill.permitted_tools if t not in set(tool_names) and t not in provided]
            checks.append(
                SkillCheck(
                    name="tools_resolvable",
                    ok=not unknown,
                    detail="all resolvable" if not unknown else f"unknown: {', '.join(unknown)}",
                )
            )

        return SkillTestReport(
            skill_id=skill.id,
            ok=all(check.ok for check in checks),
            checks=checks,
        )

    # -- provided tools (executable) -------------------------------------
    def load_provided_tools(self, skill: Skill, *, allow_code: bool = False) -> list:
        """Load the tools a skill *provides* via its ``tools.py``.

        This executes skill code in-process, so it is refused unless the caller
        passes ``allow_code=True`` (wired to an explicit user setting / approval).
        """
        if not skill.meta.provides_tools:
            return []
        if not allow_code:
            raise SkillError(
                "Loading executable skill code is disabled; enable it explicitly to "
                f"load tools provided by '{skill.id}'.",
                skill=skill.id,
            )
        tools_file = Path(skill.path) / TOOLS_FILENAME
        if not tools_file.is_file():
            raise SkillValidationError(
                f"Skill '{skill.id}' declares provides_tools but has no {TOOLS_FILENAME}.",
                skill=skill.id,
            )
        module = self._import_module(tools_file, skill.id)
        register = getattr(module, "register", None)
        if not callable(register):
            raise SkillValidationError(
                f"{TOOLS_FILENAME} for '{skill.id}' must define register(registry).",
                skill=skill.id,
            )
        registry = ToolRegistry()
        register(registry)
        provided = set(registry.names())
        declared = set(skill.meta.provides_tools)
        if not declared.issubset(provided):
            raise SkillValidationError(
                f"Skill '{skill.id}' declares tools {sorted(declared - provided)} "
                "that tools.py did not register.",
                skill=skill.id,
            )
        return registry.all()

    # -- internals --------------------------------------------------------
    def _import_module(self, tools_file: Path, skill_id: str):
        module_name = f"nexus_skill_{skill_id}_{uuid.uuid4().hex[:8]}"
        spec = importlib.util.spec_from_file_location(module_name, tools_file)
        if spec is None or spec.loader is None:  # pragma: no cover - defensive
            raise SkillValidationError(f"Could not import {tools_file}.", skill=skill_id)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def _locate(self, skill_id: str) -> Path | None:
        """Find the on-disk directory of an installed skill by id (recursively)."""
        if not skill_id:
            return None
        direct = self.root / skill_id
        if (direct / SKILL_FILENAME).is_file():
            return direct.resolve()
        if not self.root.exists():
            return None
        for md_file in self.root.rglob(SKILL_FILENAME):
            if md_file.parent.name == skill_id:
                return md_file.parent.resolve()
        return None

    def _resolve(self, skill_id: str) -> Path:
        """Resolve a child of the skills root, refusing path escapes."""
        if not skill_id or "/" in skill_id or "\\" in skill_id or skill_id in {".", ".."}:
            raise SkillInstallError(f"Invalid skill id '{skill_id}'.", skill=skill_id)
        candidate = (self.root / skill_id).resolve()
        try:
            candidate.relative_to(self.root.resolve())
        except ValueError as exc:
            raise SkillInstallError(f"Skill id '{skill_id}' escapes the skills root.", skill=skill_id) from exc
        return candidate

    @staticmethod
    def _remove_tree(target: Path) -> None:
        try:
            shutil.rmtree(target)
        except OSError as exc:
            raise SkillInstallError(f"Could not remove '{target.name}': {exc}", skill=target.name) from exc
