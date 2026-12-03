"""Universal skills system (Phase 4).

Discovers, parses, validates and loads ``SKILL.md`` packages, selects skills
for a task, maps them to permitted tools, and can install/remove/update/create
skills. The agent uses this to inject skill instructions and scope the tools it
may call.
"""

from __future__ import annotations

from .dependencies import resolve_dependencies, unmet
from .errors import (
    SkillDependencyError,
    SkillError,
    SkillInstallError,
    SkillNotFoundError,
    SkillValidationError,
)
from .loader import SKILL_FILENAME, SkillLoader, slugify
from .parser import parse_skill_md, split_front_matter
from .registry import SkillRegistry
from .schemas import (
    DependencyKind,
    FilesystemAccess,
    Skill,
    SkillCheck,
    SkillDependency,
    SkillMatch,
    SkillMeta,
    SkillPermissions,
    SkillSummary,
    SkillTestReport,
    SkillValidation,
)
from .selector import SkillSelector, tokenize
from .versioning import compare_versions, is_valid_version, parse_version

__all__ = [
    "SKILL_FILENAME",
    "DependencyKind",
    "FilesystemAccess",
    "Skill",
    "SkillCheck",
    "SkillDependency",
    "SkillError",
    "SkillDependencyError",
    "SkillInstallError",
    "SkillLoader",
    "SkillMatch",
    "SkillMeta",
    "SkillNotFoundError",
    "SkillPermissions",
    "SkillRegistry",
    "SkillSelector",
    "SkillSummary",
    "SkillTestReport",
    "SkillValidation",
    "SkillValidationError",
    "compare_versions",
    "is_valid_version",
    "parse_skill_md",
    "parse_version",
    "resolve_dependencies",
    "slugify",
    "split_front_matter",
    "tokenize",
    "unmet",
]
