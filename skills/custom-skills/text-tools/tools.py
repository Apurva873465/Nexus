"""Tools provided by the ``text-tools`` skill.

A skill's ``tools.py`` must expose ``register(registry)``. Every tool it
registers must be declared in the skill's ``provides_tools`` front-matter.
Loading this file executes skill code in-process, so it is gated behind an
explicit opt-in (see :meth:`core.skills.loader.SkillLoader.load_provided_tools`).
"""

from __future__ import annotations

import re
from typing import Any

from core.permissions.base import PermissionLevel
from core.tools.base import Tool, ToolContext, ToolResult
from core.tools.errors import ToolValidationError
from core.tools.registry import ToolRegistry


class CountWordsTool(Tool):
    name = "count_words"
    description = "Count words, characters and lines in a piece of text."
    parameters = {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "The text to analyse."},
        },
        "required": ["text"],
    }
    permission_level = PermissionLevel.SAFE
    category = "text"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        text = arguments.get("text")
        if not isinstance(text, str):
            raise ToolValidationError("'text' must be a string.")
        words = len(text.split())
        lines = len(text.splitlines()) or (1 if text else 0)
        return ToolResult.success(
            f"words={words}, characters={len(text)}, lines={lines}",
            data={"words": words, "characters": len(text), "lines": lines},
        )


class SlugifyTool(Tool):
    name = "slugify_text"
    description = "Convert text into a lowercase, hyphenated URL slug."
    parameters = {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "The text to slugify."},
        },
        "required": ["text"],
    }
    permission_level = PermissionLevel.SAFE
    category = "text"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        text = arguments.get("text")
        if not isinstance(text, str):
            raise ToolValidationError("'text' must be a string.")
        slug = re.sub(r"[^a-z0-9]+", "-", text.strip().lower()).strip("-")
        return ToolResult.success(slug, data={"slug": slug})


def register(registry: ToolRegistry) -> None:
    """Register this skill's tools."""
    registry.register(CountWordsTool())
    registry.register(SlugifyTool())
