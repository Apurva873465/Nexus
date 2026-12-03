"""In-memory tool registry.

Holds the tools available to the agent, produces the OpenAI tool schemas sent
to the model, and resolves tool names back to instances. Phase 4 (skills) and
Phase 5 (tool execution) add to this registry; Phase 3 ships a small set of
safe built-ins.
"""

from __future__ import annotations

from .base import Tool, ToolSpec
from .errors import ToolNotFoundError


class ToolRegistry:
    """A mutable collection of tools keyed by name."""

    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    # -- mutation ---------------------------------------------------------
    def register(self, tool: Tool) -> None:
        if not tool.name:
            raise ValueError("Tool must define a non-empty name")
        self._tools[tool.name] = tool

    def unregister(self, name: str) -> None:
        self._tools.pop(name, None)

    # -- lookup -----------------------------------------------------------
    def has(self, name: str) -> bool:
        return name in self._tools

    def get(self, name: str) -> Tool:
        try:
            return self._tools[name]
        except KeyError as exc:
            raise ToolNotFoundError(f"Unknown tool '{name}'.", tool=name) from exc

    def names(self) -> list[str]:
        return sorted(self._tools)

    def all(self) -> list[Tool]:
        return [self._tools[name] for name in self.names()]

    def specs(self, names: list[str] | None = None) -> list[ToolSpec]:
        selected = self._select(names)
        return [tool.spec() for tool in selected]

    # -- schemas ----------------------------------------------------------
    def subset(self, names: list[str]) -> "ToolRegistry":
        """Return a new registry containing only *names* that exist here."""
        registry = ToolRegistry()
        for name in names:
            if self.has(name):
                registry.register(self._tools[name])
        return registry

    def openai_schemas(self, names: list[str] | None = None) -> list[dict]:
        """OpenAI ``tools`` payload for the selected tools."""
        return [tool.openai_schema() for tool in self._select(names)]

    def describe(self) -> str:
        """Human-readable tool list used inside the system prompt."""
        lines = []
        for tool in self.all():
            lines.append(f"- {tool.name}: {tool.description}")
        return "\n".join(lines)

    def describe_grouped(self) -> str:
        """Tool list grouped by category (used by the UI / diagnostics)."""
        blocks = []
        grouped = self.categories()
        for category in sorted(grouped):
            lines = [f"[{category}]"]
            for name in grouped[category]:
                lines.append(f"- {name}: {self._tools[name].description}")
            blocks.append("\n".join(lines))
        return "\n".join(blocks)

    # -- categories / search ---------------------------------------------
    def categories(self) -> dict[str, list[str]]:
        """Map each category to the (sorted) tool names in it."""
        grouped: dict[str, list[str]] = {}
        for tool in self.all():
            grouped.setdefault(tool.category, []).append(tool.name)
        return {name: sorted(names) for name, names in grouped.items()}

    def by_category(self, category: str) -> list[str]:
        """Names of tools in *category* (empty when none match)."""
        return [tool.name for tool in self.all() if tool.category == category]

    def search(self, query: str) -> list[str]:
        """Names whose name/description/category contain *query* (case-insensitive)."""
        needle = query.strip().lower()
        if not needle:
            return self.names()
        matches = []
        for tool in self.all():
            haystack = f"{tool.name} {tool.description} {tool.category}".lower()
            if needle in haystack:
                matches.append(tool.name)
        return matches

    def _select(self, names: list[str] | None) -> list[Tool]:
        if names is None:
            return self.all()
        return [self._tools[name] for name in names if name in self._tools]
