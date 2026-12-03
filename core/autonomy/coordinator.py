"""Multi-agent coordination (Phase 13).

:class:`AgentCoordinator` decomposes a request into role-specific delegations,
runs each through a :class:`Dispatcher`, shares findings on the message bus,
and applies a quality check before returning an aggregated, verified result.

:class:`AgentDispatcher` binds the coordinator to the real agent brain,
instantiating one specialised :class:`~core.agent.brain.Agent` per role.
"""

from __future__ import annotations

import logging
import re
import time
from typing import Awaitable, Callable, Protocol

from ..agent.brain import Agent
from ..agent.schemas import AgentRequest
from ..llm.schemas import ChatMessage
from .bus import MessageBus
from .schemas import (
    AgentRole,
    CoordinationResult,
    Delegation,
    SpecialistResult,
)
from .specialists import DEFAULT_SPECIALISTS, SpecialistRegistry, SpecialistSpec

QualityChecker = Callable[[str, list[SpecialistResult]], Awaitable[tuple[bool, list[str], str]]]

# Role detection keywords, tried in pipeline order.
_ROLE_KEYWORDS: list[tuple[AgentRole, tuple[str, ...]]] = [
    (
        AgentRole.RESEARCH,
        (
            "research", "investigate", "find out", "look up", "gather",
            "compare", "analys", "summar", "sources", "report on", "explore",
        ),
    ),
    (
        AgentRole.CODING,
        (
            "code", "script", "program", "function", "implement", "debug",
            "bug", "refactor", "compile", "unit test", "class ", "fix the",
        ),
    ),
    (
        AgentRole.MEDIA,
        (
            "image", "video", "audio", "voiceover", "render", "thumbnail",
            "poster", "animation", "banner", "edit the video", "screenshot",
        ),
    ),
]

_CLAUSE_SPLIT = re.compile(r"\bthen\b|\bafter that\b|;", flags=re.IGNORECASE)


def _detect_role(text: str) -> AgentRole | None:
    lowered = text.lower()
    for role, keywords in _ROLE_KEYWORDS:
        if any(keyword in lowered for keyword in keywords):
            return role
    return None


class Dispatcher(Protocol):
    """Executes a single specialist delegation."""

    async def dispatch(
        self,
        spec: SpecialistSpec,
        instruction: str,
        *,
        history: list[ChatMessage] | None = None,
        provider: str | None = None,
        model: str | None = None,
    ) -> SpecialistResult: ...


class AgentDispatcher:
    """A :class:`Dispatcher` backed by the real agent brain."""

    def __init__(
        self,
        base_agent: Agent,
        *,
        specialists: SpecialistRegistry | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.base_agent = base_agent
        self.specialists = specialists or SpecialistRegistry(DEFAULT_SPECIALISTS)
        self.logger = logger or logging.getLogger("nexus.autonomy.dispatcher")
        self._agents: dict[AgentRole, Agent] = {}

    def _agent_for(self, spec: SpecialistSpec) -> Agent:
        cached = self._agents.get(spec.role)
        if cached is not None:
            return cached
        base = self.base_agent
        registry = base.registry
        if spec.tools:
            allowed = set(spec.tools)
            registry = registry.subset(
                [name for name in registry.names() if name in allowed]
            )
        agent = Agent(
            base.manager,
            workspace_root=base.workspace_root,
            registry=registry,
            permissions=base.permissions,
            runner=base.runner,
            runtime=base.runtime,
            audit=base.audit,
            limits=base.limits,
            system_prompt=spec.system_prompt,
            task=spec.task,
            logger=self.logger.getChild(spec.role.value),
            skill_loader=base.skill_loader,
            skills=base.skill_registry,
            allow_skill_code=base.allow_skill_code,
            max_skills=base.max_skills,
            skill_min_score=base.skill_min_score,
        )
        self._agents[spec.role] = agent
        return agent

    async def dispatch(
        self,
        spec: SpecialistSpec,
        instruction: str,
        *,
        history: list[ChatMessage] | None = None,
        provider: str | None = None,
        model: str | None = None,
    ) -> SpecialistResult:
        agent = self._agent_for(spec)
        request = AgentRequest(
            message=instruction,
            history=list(history or []),
            provider=provider,
            model=model,
        )
        result = await agent.run(request)
        return SpecialistResult(
            role=spec.role,
            instruction=instruction,
            status=result.status.value,
            output=result.output,
            tool_calls=result.tool_calls,
            issues=list(result.issues),
            error=result.error,
            duration_ms=result.duration_ms,
        )


class AgentCoordinator:
    """Coordinate specialist agents on a shared goal."""

    def __init__(
        self,
        dispatcher: Dispatcher,
        *,
        specialists: SpecialistRegistry | None = None,
        bus: MessageBus | None = None,
        quality_checker: QualityChecker | None = None,
        logger: logging.Logger | None = None,
        max_delegations: int = 4,
    ) -> None:
        self.dispatcher = dispatcher
        self.specialists = specialists or SpecialistRegistry(DEFAULT_SPECIALISTS)
        self.bus = bus if bus is not None else MessageBus()
        self.quality_checker = quality_checker
        self.logger = logger or logging.getLogger("nexus.autonomy.coordinator")
        self.max_delegations = max(1, int(max_delegations))

    # -- planning ---------------------------------------------------------
    def plan_delegations(self, message: str) -> list[Delegation]:
        """Split *message* into role-specific delegations (heuristic, no model)."""
        text = (message or "").strip()
        if not text:
            return []

        clauses = [c.strip() for c in _CLAUSE_SPLIT.split(text) if c.strip()]
        if not clauses:
            clauses = [text]

        delegations: list[Delegation] = []
        for clause in clauses:
            role = _detect_role(clause) or AgentRole.GENERAL
            if delegations and delegations[-1].role == role:
                # Merge consecutive runs of the same role.
                delegations[-1].instruction += f" {clause}"
                continue
            delegations.append(Delegation(role=role, instruction=clause))

        return delegations[: self.max_delegations]

    # -- execution --------------------------------------------------------
    async def coordinate(
        self,
        message: str,
        *,
        goal: str | None = None,
        history: list[ChatMessage] | None = None,
        delegations: list[Delegation] | None = None,
        quality_check: bool = True,
    ) -> CoordinationResult:
        """Run all delegations, share results, verify and aggregate."""
        started = time.perf_counter()
        target = goal or message
        plan = delegations if delegations is not None else self.plan_delegations(message)

        if not plan:
            return CoordinationResult(
                goal=target,
                status="failed",
                output="",
                completed=False,
                issues=["No delegations could be derived from the request."],
                quality_summary="Nothing to run.",
                duration_ms=round((time.perf_counter() - started) * 1000, 1),
            )

        self.bus.publish("coordinator", "goal", target)
        results: list[SpecialistResult] = []

        for index, delegation in enumerate(plan, start=1):
            spec = self.specialists.get(delegation.role)
            self.bus.publish(
                "coordinator",
                "delegate",
                f"[{index}/{len(plan)}] {spec.name}: {delegation.instruction}",
                data={"role": delegation.role.value},
            )
            result = await self.dispatcher.dispatch(
                spec, delegation.instruction, history=history
            )
            results.append(result)
            self.bus.publish(
                result.role.value,
                f"result:{result.role.value}",
                result.output or result.error or "(no output)",
                data={"status": result.status, "tool_calls": result.tool_calls},
            )

        completed, issues, quality_summary = await self._quality_check(target, results)
        output = self._aggregate(results)

        failed = [r for r in results if r.status not in ("completed", "partial")]
        status = "completed" if completed and not failed else ("partial" if output else "failed")

        return CoordinationResult(
            goal=target,
            status=status,
            output=output,
            results=results,
            completed=completed,
            issues=issues,
            quality_summary=quality_summary,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
        )

    # -- helpers ----------------------------------------------------------
    async def _quality_check(
        self, goal: str, results: list[SpecialistResult]
    ) -> tuple[bool, list[str], str]:
        if self.quality_checker is not None:
            return await self.quality_checker(goal, results)

        issues: list[str] = []
        for result in results:
            if result.error:
                issues.append(f"{result.role.value}: {result.error}")
            elif result.status not in ("completed", "partial"):
                issues.append(f"{result.role.value}: {result.status}")
            elif not result.output.strip():
                issues.append(f"{result.role.value}: produced no output")
        completed = not issues
        summary = (
            "All specialist delegates produced verified output."
            if completed
            else f"{len(issues)} specialist issue(s) detected."
        )
        return completed, issues, summary

    @staticmethod
    def _aggregate(results: list[SpecialistResult]) -> str:
        blocks: list[str] = []
        for result in results:
            header = f"## {result.role.value.title()} agent"
            body = result.output.strip() or result.error or "(no output)"
            blocks.append(f"{header}\n{body}")
        return "\n\n".join(blocks)
