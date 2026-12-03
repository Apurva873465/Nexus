"""In-memory skill registry.

Holds the skills discovered on disk (or installed at runtime), keyed by id
(the skill's directory name). Produces the compact descriptions used by the
agent system prompt and resolves a set of selected skills to their permitted
tool names.
"""

from __future__ import annotations

from .errors import SkillNotFoundError
from .schemas import Skill, SkillSummary


class SkillRegistry:
    """A mutable collection of skills keyed by id."""

    def __init__(self) -> None:
        self._skills: dict[str, Skill] = {}

    # -- mutation ---------------------------------------------------------
    def register(self, skill: Skill) -> None:
        if not skill.id:
            raise ValueError("Skill must have a non-empty id")
        self._skills[skill.id] = skill

    def unregister(self, skill_id: str) -> None:
        self._skills.pop(skill_id, None)

    # -- lookup -----------------------------------------------------------
    def has(self, skill_id: str) -> bool:
        return skill_id in self._skills

    def get(self, skill_id: str) -> Skill:
        try:
            return self._skills[skill_id]
        except KeyError as exc:
            raise SkillNotFoundError(f"Unknown skill '{skill_id}'.", skill=skill_id) from exc

    def ids(self) -> list[str]:
        return sorted(self._skills)

    def all(self) -> list[Skill]:
        return [self._skills[skill_id] for skill_id in self.ids()]

    def summaries(self) -> list[SkillSummary]:
        return [skill.summary() for skill in self.all()]

    # -- sets -------------------------------------------------------------
    def subset(self, skill_ids: list[str]) -> "SkillRegistry":
        """Return a new registry containing only the ids that exist here."""
        registry = SkillRegistry()
        for skill_id in skill_ids:
            if self.has(skill_id):
                registry.register(self._skills[skill_id])
        return registry

    def permitted_tools(self, skill_ids: list[str]) -> list[str]:
        """The union of the permitted tools declared by *skill_ids*."""
        tools: list[str] = []
        seen: set[str] = set()
        for skill_id in skill_ids:
            if not self.has(skill_id):
                continue
            for tool in self.get(skill_id).permitted_tools:
                if tool not in seen:
                    seen.add(tool)
                    tools.append(tool)
        return tools

    # -- rendering --------------------------------------------------------
    def describe(self, skill_ids: list[str] | None = None) -> str:
        """Human-readable skill list for the agent system prompt."""
        skills = self.all() if skill_ids is None else [s for s in self.all() if s.id in set(skill_ids)]
        lines = []
        for skill in skills:
            lines.append(f"- {skill.id}: {skill.meta.description}")
        return "\n".join(lines)

    def __len__(self) -> int:
        return len(self._skills)

    def __contains__(self, skill_id: object) -> bool:
        return skill_id in self._skills
