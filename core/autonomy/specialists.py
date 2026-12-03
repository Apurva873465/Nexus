"""Specialist agent definitions (Phase 13).

Each :class:`SpecialistSpec` describes a role-specific agent: a system prompt
that shapes its behaviour, the planner task key it maps to, and an optional
tool allow-list. The coordinator instantiates one agent per role on demand.
"""

from __future__ import annotations

from dataclasses import dataclass

from .schemas import AgentRole

_RESEARCH_PROMPT = (
    "You are the Nexus RESEARCH specialist. Gather, compare and synthesise "
    "information into a clear, well-structured brief with sources and key "
    "findings. Prefer primary evidence, note uncertainty explicitly, and never "
    "invent facts. Finish with a concise summary of what was established."
)

_CODING_PROMPT = (
    "You are the Nexus CODING specialist. Write, run and debug code to solve "
    "the task. Produce complete, working code (no placeholders), run it where "
    "possible, read the errors, and iterate until it works. Report exactly what "
    "you changed and the evidence that it works."
)

_MEDIA_PROMPT = (
    "You are the Nexus MEDIA specialist. Create, edit and assemble images, "
    "audio and video assets using the media tools. Verify each asset exists and "
    "is valid before delivery, and summarise the produced artifacts."
)

_GENERAL_PROMPT = (
    "You are the Nexus GENERAL specialist. Complete the delegated sub-task "
    "precisely and concisely, using tools when they help, and report a clear, "
    "self-contained result."
)

_QUALITY_PROMPT = (
    "You are the Nexus QUALITY specialist. Review the work produced by the "
    "other agents against the original goal. Identify gaps, contradictions and "
    "unverified claims, and state clearly whether the goal was met."
)


@dataclass(frozen=True)
class SpecialistSpec:
    """A role-specific agent configuration."""

    role: AgentRole
    name: str
    description: str
    system_prompt: str
    task: str = "reasoning"
    tools: tuple[str, ...] | None = None  # None = the full tool registry


DEFAULT_SPECIALISTS: dict[AgentRole, SpecialistSpec] = {
    AgentRole.GENERAL: SpecialistSpec(
        role=AgentRole.GENERAL,
        name="General Agent",
        description="Handles general, mixed or catch-all sub-tasks.",
        system_prompt=_GENERAL_PROMPT,
        task="reasoning",
    ),
    AgentRole.RESEARCH: SpecialistSpec(
        role=AgentRole.RESEARCH,
        name="Research Agent",
        description="Gathers and synthesises information.",
        system_prompt=_RESEARCH_PROMPT,
        task="research",
    ),
    AgentRole.CODING: SpecialistSpec(
        role=AgentRole.CODING,
        name="Coding Agent",
        description="Writes, runs and debugs code.",
        system_prompt=_CODING_PROMPT,
        task="coding",
    ),
    AgentRole.MEDIA: SpecialistSpec(
        role=AgentRole.MEDIA,
        name="Media Agent",
        description="Creates and edits media assets.",
        system_prompt=_MEDIA_PROMPT,
        task="reasoning",
    ),
    AgentRole.QUALITY: SpecialistSpec(
        role=AgentRole.QUALITY,
        name="Quality Agent",
        description="Verifies delivered work against the goal.",
        system_prompt=_QUALITY_PROMPT,
        task="reasoning",
    ),
}


class SpecialistRegistry:
    """Look up specialist specs by role."""

    def __init__(self, specs: dict[AgentRole, SpecialistSpec] | None = None) -> None:
        self._specs = dict(specs or DEFAULT_SPECIALISTS)

    def get(self, role: AgentRole) -> SpecialistSpec:
        return self._specs[role]

    def has(self, role: AgentRole) -> bool:
        return role in self._specs

    def list(self) -> list[SpecialistSpec]:
        return list(self._specs.values())

    def roles(self) -> list[AgentRole]:
        return list(self._specs.keys())
