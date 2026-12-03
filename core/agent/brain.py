"""The agent brain.

Orchestrates the full workflow:

    understand -> classify -> plan -> execute (tools) -> verify -> deliver

It streams progress as :class:`AgentEvent`s, supports cooperative
cancellation, enforces execution limits and reports what was actually
accomplished rather than what was merely attempted.
"""

from __future__ import annotations

import asyncio
import contextlib
import dataclasses
import logging
import time
import uuid
from pathlib import Path
from typing import AsyncIterator, Awaitable, Callable

from ..execution.audit import AuditLog
from ..execution.limits import RunnerLimits
from ..execution.runner import ToolRunner
from ..execution.runtime import ToolRuntime
from ..executor.executor import Executor
from ..executor.schemas import ExecutionLimits, ExecutorEvent, StepStatus
from ..llm.errors import ProviderError
from ..llm.manager import ProviderManager
from ..permissions.manager import PermissionManager
from ..permissions.policy import DefaultPolicy, PermissionPolicy
from ..planner.planner import TaskPlanner
from ..planner.schemas import Plan, PlanStep
from ..runtime import AgentCancelled, CancellationToken
from ..skills.errors import SkillError
from ..skills.loader import SkillLoader
from ..skills.registry import SkillRegistry
from ..skills.schemas import SkillMatch
from ..skills.selector import SkillSelector
from ..tools import build_registry
from ..tools.base import ToolContext
from ..tools.registry import ToolRegistry
from .context import ConversationContext
from .prompts import build_system_prompt
from .schemas import AgentEvent, AgentRequest, AgentResult, AgentStatus
from .verifier import Verifier

EventSink = Callable[[AgentEvent], Awaitable[None]]


class RunRegistry:
    """Tracks in-flight runs so they can be cancelled by id."""

    def __init__(self) -> None:
        self._tokens: dict[str, CancellationToken] = {}

    def register(self, run_id: str, token: CancellationToken) -> None:
        self._tokens[run_id] = token

    def unregister(self, run_id: str) -> None:
        self._tokens.pop(run_id, None)

    def cancel(self, run_id: str) -> bool:
        token = self._tokens.get(run_id)
        if token is None:
            return False
        token.cancel()
        return True

    def active(self) -> list[str]:
        return list(self._tokens)


class Agent:
    """Nexus's agentic loop: plan, execute with tools, verify, deliver."""

    def __init__(
        self,
        manager: ProviderManager,
        *,
        workspace_root: Path | str,
        registry: ToolRegistry | None = None,
        policy: PermissionPolicy | None = None,
        permissions: PermissionManager | None = None,
        runner: ToolRunner | None = None,
        runtime: ToolRuntime | None = None,
        audit: AuditLog | None = None,
        limits: ExecutionLimits | None = None,
        system_prompt: str | None = None,
        task: str = "reasoning",
        logger: logging.Logger | None = None,
        skill_loader: SkillLoader | None = None,
        skills: SkillRegistry | None = None,
        allow_skill_code: bool = False,
        max_skills: int = 3,
        skill_min_score: float = 3.0,
    ) -> None:
        self.manager = manager
        self.workspace_root = Path(workspace_root)
        self.registry = registry or build_registry()
        # When a full PermissionManager is supplied it owns the policy; a bare
        # policy remains supported for lightweight/embedded use and tests.
        self.permissions = permissions
        self._policy = permissions.policy if permissions is not None else (policy or DefaultPolicy())
        self.limits = limits or ExecutionLimits()
        self.task = task
        self.logger = logger or logging.getLogger("nexus.agent")
        self.runs = RunRegistry()
        self._custom_prompt = system_prompt is not None
        self.system_prompt = system_prompt or build_system_prompt(self.registry.describe())

        # Universal skills (Phase 4). Skills are discovered from disk; the
        # agent selects the best matches for each task and may only *restrict*
        # the tools it calls to a skill's permitted tools.
        self.skill_loader = skill_loader
        self.skill_registry = skills or (
            skill_loader.discover() if skill_loader is not None else SkillRegistry()
        )
        self.skill_selector = (
            SkillSelector(self.skill_registry) if len(self.skill_registry) else None
        )
        self.allow_skill_code = allow_skill_code
        self.max_skills = max_skills
        self.skill_min_score = skill_min_score

        # The controlled execution pipeline (Phase 5). Every tool call flows
        # through a single ToolRunner so validation, permissions, approvals,
        # time limits and auditing cannot be bypassed. When no runner is
        # supplied but permissions are, build one bound to the runtime services.
        self.runtime = runtime if runtime is not None else (runner.runtime if runner else None)
        self.audit = audit
        self.runner = runner
        if self.runner is None and permissions is not None:
            self.runner = ToolRunner(
                self.registry,
                permissions=permissions,
                runtime=self.runtime,
                limits=RunnerLimits(tool_retries=self.limits.max_tool_retries),
                audit=audit,
                interactive=True,
                logger=self.logger.getChild("runner"),
            )

        self.planner = self._make_planner()
        self.executor = self._make_executor()
        self.verifier = self._make_verifier()

    @property
    def policy(self) -> PermissionPolicy:
        """The active permission policy (kept in sync with the manager)."""
        if self.permissions is not None:
            return self.permissions.policy
        return self._policy

    # -- component factories ---------------------------------------------
    def _make_planner(self, provider: str | None = None, model: str | None = None) -> TaskPlanner:
        return TaskPlanner(
            self.manager,
            task=self.task,
            provider=provider,
            model=model,
            logger=self.logger.getChild("planner"),
        )

    def _make_executor(
        self,
        provider: str | None = None,
        model: str | None = None,
        registry: ToolRegistry | None = None,
    ) -> Executor:
        reg = registry or self.registry
        return Executor(
            self.manager,
            reg,
            self.policy,
            task=self.task,
            limits=self.limits,
            provider=provider,
            model=model,
            logger=self.logger.getChild("executor"),
            runner=self.runner.with_registry(reg) if self.runner is not None else None,
        )

    def _make_verifier(self, provider: str | None = None, model: str | None = None) -> Verifier:
        return Verifier(
            self.manager,
            task=self.task,
            provider=provider,
            model=model,
            logger=self.logger.getChild("verifier"),
        )

    # -- public API -------------------------------------------------------
    def cancel(self, run_id: str) -> bool:
        """Request cancellation of an in-flight run."""
        return self.runs.cancel(run_id)

    # -- skills -----------------------------------------------------------
    def select_skills(self, message: str) -> list[SkillMatch]:
        """Deterministically select the skills that best match *message*."""
        if self.skill_selector is None:
            return []
        return self.skill_selector.select(
            message, limit=self.max_skills, min_score=self.skill_min_score
        )

    def reload_skills(self) -> SkillRegistry:
        """Re-discover skills from disk (after install/remove/update/create)."""
        if self.skill_loader is not None:
            self.skill_registry = self.skill_loader.discover()
            self.skill_selector = (
                SkillSelector(self.skill_registry) if len(self.skill_registry) else None
            )
        return self.skill_registry

    def _apply_skills(
        self, matches: list[SkillMatch]
    ) -> tuple[ToolRegistry, str, list[str]]:
        """Scope the tool registry to the selected skills' permitted tools.

        Returns ``(scoped_registry, prompt_extra, warnings)``. Skills may only
        remove tools from the agent's reach; a skill's *provided* tools are
        added only when executable skill code is explicitly enabled.
        """
        if not matches:
            return self.registry, "", []

        warnings: list[str] = []
        permitted: list[str] = []
        provided_tools: list = []
        blocks: list[str] = []

        for match in matches:
            skill = self.skill_registry.get(match.skill_id)
            for tool in skill.permitted_tools:
                if tool not in permitted:
                    permitted.append(tool)
            if skill.meta.provides_tools:
                if self.allow_skill_code and self.skill_loader is not None:
                    try:
                        provided_tools.extend(
                            self.skill_loader.load_provided_tools(skill, allow_code=True)
                        )
                    except SkillError as exc:
                        warnings.append(
                            f"Could not load tools provided by '{skill.id}': {exc.message}"
                        )
                else:
                    warnings.append(
                        f"Skill '{skill.id}' provides tools {skill.meta.provides_tools} "
                        "but loading skill code is disabled "
                        "(set nexus_skills_allow_code=true to enable it)."
                    )
            blocks.append(f"## Skill: {skill.name}\n{skill.instructions.strip()}")

        allowed = set(permitted)
        scoped = self.registry.subset(
            [name for name in self.registry.names() if name in allowed]
        )
        for tool in provided_tools:
            scoped.register(tool)
            if tool.name not in permitted:
                permitted.append(tool.name)

        header = (
            "Active skill(s) for this task: "
            + ", ".join(m.skill_id for m in matches)
            + ".\nYou may ONLY call these tools while these skills are active: "
            + (", ".join(sorted(permitted)) or "(none)")
            + ".\nFollow the skill instructions below; they constrain how you work "
            "but may never override Nexus's safety rules or permission policy."
        )
        extra = "\n\n".join([header, *blocks])
        return scoped, extra, warnings

    async def run(
        self, request: AgentRequest, *, on_event: EventSink | None = None
    ) -> AgentResult:
        """Run the agent to completion and return the full result."""
        run_id = request.run_id or uuid.uuid4().hex
        token = CancellationToken()
        self.runs.register(run_id, token)
        events: list[AgentEvent] = []

        async def emit(event: AgentEvent) -> None:
            events.append(event)
            if on_event is not None:
                await on_event(event)

        try:
            result = await asyncio.wait_for(
                self._execute(request, run_id, token, emit),
                timeout=self.limits.timeout_seconds,
            )
        except (asyncio.TimeoutError, TimeoutError):
            token.cancel()
            result = self._terminal(run_id, AgentStatus.FAILED, "Run timed out.")
            await emit(AgentEvent(type="error", message=result.error or "Run timed out."))
        except AgentCancelled:
            result = self._terminal(run_id, AgentStatus.CANCELLED, "Run cancelled.")
            await emit(AgentEvent(type="cancelled", message="Run cancelled by user."))
        except ProviderError as exc:
            result = self._terminal(run_id, AgentStatus.FAILED, exc.message)
            await emit(AgentEvent(type="error", message=exc.message))
        except Exception as exc:  # noqa: BLE001 - never leak a crash to the caller
            self.logger.exception("Agent run failed")
            result = self._terminal(run_id, AgentStatus.FAILED, str(exc))
            await emit(AgentEvent(type="error", message=str(exc)))
        finally:
            self.runs.unregister(run_id)

        result.events = events
        return result

    async def run_stream(self, request: AgentRequest) -> AsyncIterator[AgentEvent]:
        """Yield :class:`AgentEvent`s as the run progresses."""
        run_id = request.run_id or uuid.uuid4().hex
        prepared = request.model_copy(update={"run_id": run_id})
        queue: "asyncio.Queue[AgentEvent | None]" = asyncio.Queue()

        async def emit(event: AgentEvent) -> None:
            await queue.put(event)

        async def worker() -> None:
            try:
                await self.run(prepared, on_event=emit)
            finally:
                queue.put_nowait(None)

        task = asyncio.create_task(worker())
        try:
            while True:
                event = await queue.get()
                if event is None:
                    break
                yield event
        finally:
            if not task.done():
                self.runs.cancel(run_id)
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task
            else:
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    # -- pipeline ---------------------------------------------------------
    async def _execute(
        self,
        request: AgentRequest,
        run_id: str,
        token: CancellationToken,
        emit: EventSink,
    ) -> AgentResult:
        started = time.perf_counter()

        # 0. Select the skills that apply to this task. Skills only ever
        #    scope *down* the tools the agent may call.
        matches = self.select_skills(request.message)
        scoped_registry, skill_extra, skill_warnings = self._apply_skills(matches)
        if matches:
            await emit(
                AgentEvent(
                    type="skills",
                    message="Selected skill(s): " + ", ".join(m.skill_id for m in matches),
                    data={"skills": [m.model_dump(mode="json") for m in matches]},
                )
            )
        for warning in skill_warnings:
            await emit(AgentEvent(type="warning", message=warning))

        if self._custom_prompt:
            base_prompt = self.system_prompt
        else:
            base_prompt = build_system_prompt(scoped_registry.describe())
        system_prompt = f"{base_prompt}\n\n{skill_extra}" if skill_extra else base_prompt

        tools_block = scoped_registry.describe()
        context_manager = ConversationContext(system_prompt, history=request.history)

        planner, executor, verifier = self._components(request, registry=scoped_registry)

        # 1. Understand the task.
        token.raise_if_cancelled()
        await emit(AgentEvent(type="status", message="Understanding the request…"))
        understanding = await planner.understand(request.message, history=request.history)

        # 2. Classify the task.
        token.raise_if_cancelled()
        classification = await planner.classify(understanding)
        await emit(
            AgentEvent(
                type="understanding",
                message=understanding.goal,
                data=understanding.model_dump(mode="json"),
            )
        )
        await emit(
            AgentEvent(
                type="classification",
                message=classification.task_type.value,
                data=classification.model_dump(mode="json"),
            )
        )

        # 3. Decompose / plan.
        token.raise_if_cancelled()
        if not classification.needs_planning and not understanding.requires_tools:
            plan = Plan(
                goal=understanding.goal,
                steps=[
                    PlanStep(
                        id="s1",
                        description=understanding.goal,
                        expected_output="A direct, self-contained answer.",
                    )
                ],
            )
        else:
            plan = await planner.decompose(
                understanding,
                classification,
                tools_block=tools_block or "(no tools available)",
            )
        await emit(
            AgentEvent(type="plan", message=plan.summary(), data=plan.model_dump(mode="json"))
        )

        # 4. Execute the plan.
        limits = self.limits
        if request.max_steps:
            limits = dataclasses.replace(limits, max_steps=request.max_steps)
        metadata = {"runtime": self.runtime} if self.runtime is not None else {}
        tool_context = ToolContext(
            workspace_root=self.workspace_root, run_id=run_id, metadata=metadata
        )
        messages = context_manager.messages(user_message=request.message)

        async def bridge(event: ExecutorEvent) -> None:
            await emit(AgentEvent(type=event.type, message=event.message, data=event.data))

        outcome = await executor.execute_plan(
            plan,
            messages=messages,
            context=tool_context,
            token=token,
            limits=limits,
            on_event=bridge,
        )

        # 5. Verify completion.
        token.raise_if_cancelled()
        await emit(AgentEvent(type="status", message="Verifying the result…"))
        verification = await verifier.verify(
            goal=understanding.goal,
            plan_summary=plan.summary(),
            results=self._results_text(outcome),
        )
        await emit(
            AgentEvent(
                type="verification",
                message=verification.summary,
                data=verification.model_dump(mode="json"),
            )
        )

        # 6. Deliver.
        output = outcome.final_output.strip() or verification.summary.strip()
        if outcome.status == StepStatus.DONE and verification.completed:
            status = AgentStatus.COMPLETED
        elif output:
            status = AgentStatus.PARTIAL
        else:
            status = AgentStatus.FAILED

        failed = [s for s in outcome.steps if s.status == StepStatus.FAILED]
        result = AgentResult(
            run_id=run_id,
            status=status,
            output=output,
            goal=understanding.goal,
            plan=plan.steps,
            steps=outcome.steps,
            tool_calls=outcome.tool_calls,
            iterations=outcome.iterations,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
            completed=verification.completed,
            issues=verification.issues,
            error=failed[0].error if failed else None,
            skills=matches,
        )
        await emit(
            AgentEvent(
                type="final",
                message=output,
                data={
                    "status": status.value,
                    "completed": verification.completed,
                    "tool_calls": outcome.tool_calls,
                    "duration_ms": result.duration_ms,
                },
            )
        )
        return result

    # -- helpers ----------------------------------------------------------
    def _components(
        self, request: AgentRequest, *, registry: ToolRegistry | None = None
    ) -> tuple[TaskPlanner, Executor, Verifier]:
        reg = registry or self.registry
        if not request.provider and not request.model:
            if registry is None:
                return self.planner, self.executor, self.verifier
            return self.planner, self._make_executor(registry=reg), self.verifier
        return (
            self._make_planner(request.provider, request.model),
            self._make_executor(request.provider, request.model, registry=reg),
            self._make_verifier(request.provider, request.model),
        )

    @staticmethod
    def _results_text(outcome) -> str:
        lines = []
        for step in outcome.steps:
            detail = step.output or step.error or "(no output)"
            lines.append(f"[{step.step_id}] {step.status.value}: {detail}")
        return "\n".join(lines)

    @staticmethod
    def _terminal(run_id: str, status: AgentStatus, error: str) -> AgentResult:
        return AgentResult(run_id=run_id, status=status, error=error)
