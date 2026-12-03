"""SKILL.md parsing.

A ``SKILL.md`` file is YAML front-matter delimited by ``---`` lines, followed
by a Markdown body of natural-language instructions::

    ---
    name: research
    description: Research a topic using workspace documents.
    version: 1.0.0
    tags: [research, search]
    requires_tools: [list_files, read_file]
    permissions:
      tools: [list_files, read_file]
      filesystem: read
    ---

    # Research

    1. List the available documents ...
"""

from __future__ import annotations

import re

import yaml
from pydantic import ValidationError

from .errors import SkillValidationError
from .schemas import SkillMeta
from .versioning import is_valid_version

_FRONT_MATTER = re.compile(r"^\ufeff?\s*---[ \t]*\r?\n(?P<meta>.*?)\r?\n---[ \t]*\r?\n?(?P<body>.*)$", re.DOTALL)


def split_front_matter(text: str) -> tuple[dict, str]:
    """Return ``(front_matter_dict, body)`` for *text*.

    Raises :class:`SkillValidationError` if the file has no YAML front-matter.
    """
    match = _FRONT_MATTER.match(text)
    if not match:
        raise SkillValidationError(
            "SKILL.md must begin with a YAML front-matter block delimited by '---'."
        )
    raw_meta = match.group("meta")
    body = match.group("body") or ""
    try:
        data = yaml.safe_load(raw_meta)
    except yaml.YAMLError as exc:
        raise SkillValidationError(f"Invalid YAML front-matter: {exc}") from exc
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise SkillValidationError("SKILL.md front-matter must be a mapping of key/value pairs.")
    # Normalise keys to strings (YAML may key on e.g. 'on').
    return {str(k): v for k, v in data.items()}, body


def parse_skill_meta(front_matter: dict) -> SkillMeta:
    """Validate *front_matter* into a :class:`SkillMeta`."""
    try:
        meta = SkillMeta.model_validate(front_matter)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()
        )
        raise SkillValidationError(f"Invalid skill metadata: {problems}") from exc

    if not meta.name.strip():
        raise SkillValidationError("Skill 'name' must not be empty.")
    if not meta.description.strip():
        raise SkillValidationError("Skill 'description' must not be empty.")
    if not is_valid_version(meta.version):
        raise SkillValidationError(
            f"Skill 'version' must be a semantic version (MAJOR.MINOR.PATCH); got {meta.version!r}."
        )
    return meta


def parse_skill_md(text: str) -> tuple[SkillMeta, str]:
    """Parse a ``SKILL.md`` document into ``(meta, instructions)``."""
    front_matter, body = split_front_matter(text)
    meta = parse_skill_meta(front_matter)
    return meta, body.strip()
