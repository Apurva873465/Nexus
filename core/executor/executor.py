"""Multi-step executor.

Runs a :class:`~core.planner.schemas.Plan` step by step. Each step is a small
ReAct loop: the model may call tools, their results are fed back, and the loop
continues until the model produces a final answer or a limit is hit.

Responsibilities:
- tool calling and tool-result processing,
- permission checks before any tool runs,
- bounded error recovery (retryable tool/model failures) with iteration limits,
- progress events and cooperative cancellation.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Awaitable, Callable

from ..execution.limits import RunnerLimits
from ..execution.runner import ToolRunner
from ..llm.errors import ProviderError
from ..llm.manager import ProviderManager
from ..llm.schemas import ChatMessage, ChatRequest, ToolCall
from ..permissions.manager import PermissionManager, PolicyPermissions
from ..permissions.policy import PermissionPolicy
from ..planner.schemas import Plan, PlanStep
from ..runtime import CancellationToken
from ..tools.base import ToolContext, parse_arguments
from ..tools.registry import ToolRegistry
from .schemas import (
    CapturedToolCall,
    ExecutionLimits,
    ExecutionOutcome,
    ExecutorEvent,
    StepResult,
    StepStatus,
)

EventSink = Callable[[ExecutorEvent], Awaitable[None]]


async def _noop(_event: ExecutorEvent) -> None:  # pragma: no cover - trivial
    return None


class Executor:
    """Executes plans using an LLM plus the tool registry."""

    def __init__(
        self,
        manager: ProviderManager,
        registry: ToolRegistry,
        policy: PermissionPolicy,
        *,
        task: str = "reasoning",
        limits: ExecutionLimits | None = None,
        logger: logging.Logger | None = None,
        provider: str | None = None,
        model: str | None = None,
        runner: ToolRunner | None = None,
        permissions: PermissionManager | None = None,
    ) -> None:
        self.manager = manager
        self.registry = registry
        self.policy = policy
        self.task = task
        self.limits = limits or ExecutionLimits()
        self.logger = logger or logging.getLogger("nexus.agent.executor")
        self.provider = provider
        self.model = model

        # Every tool call goes through the one controlled pipeline (validate ->
        # permission/approval -> run with a time limit -> validate output ->
        # audit). A pre-built runner (with a live approval broker) is used when
        # supplied; otherwise we bind one to the given policy. Without a real
        # permission manager there is no approval client, so approval-worthy
        # calls are reported (not blocked) rather than waiting on a broker.
        if runner is not None:
            self.runner = runner
        else:
            perms = permissions or PolicyPermissions(policy)
            self.runner = ToolRunner(
                registry,
                permissions=perms,
                limits=RunnerLimits(tool_retries=self.limits.max_tool_retries),
                interactive=permissions is not None,
                logger=self.logger.getChild("runner"),
            )

    # -- orchestration ----------------------------------------------------
    async def execute_plan(
        self,
        plan: Plan,
        *,
        messages: list[ChatMessage],
        context: ToolContext,
        token: CancellationToken | None = None,
        limits: ExecutionLimits | None = None,
        on_event: EventSink | None = None,
    ) -> ExecutionOutcome:
        token = token or CancellationToken()
        limits = limits or self.limits
        emit = on_event or _noop
        started = time.perf_counter()

        steps = plan.steps[: limits.max_steps]
        working = list(messages)
        if steps:
            working.append(
                ChatMessage(role="assistant", content=f"Plan:\n{plan.summary()}")
            )

        results: list[StepResult] = []
        total_tool_calls = 0
        total_iterations = 0
        remaining_tools = limits.max_tool_calls
        overall = StepStatus.DONE
        final_output = ""

        for index, step in enumerate(steps):
            token.raise_if_cancelled()
            await emit(
                ExecutorEvent(
                    "step_start",
                    step.description,
                    {"step_id": step.id, "index": index + 1, "total": len(steps)},
                )
            )
            result, working, used = await self._run_step(
                step, working, context, token, limits, remaining_tools, emit
            )
            remaining_tools -= used
            total_tool_calls += used
            total_iterations += result.iterations
            results.append(result)
            await emit(
                ExecutorEvent(
                    "step_done",
                    result.output or result.error or "",
                    {
                        "step_id": step.id,
                        "status": result.status.value,
                        "tool_calls": len(result.tool_calls),
                        "output": result.output[:2000],
                        "error": result.error,
                    },
                )
            )
            if result.status == StepStatus.DONE and result.output:
                final_output = result.output
            if result.status == StepStatus.FAILED:
                overall = StepStatus.FAILED
                for remaining in steps[index + 1 :]:
                    results.append(
                        StepResult(
                            step_id=remaining.id,
                            description=remaining.description,
                            status=StepStatus.SKIPPED,
                            error="Skipped after an earlier step failed.",
                        )
                    )
                break

        return ExecutionOutcome(
            status=overall,
            steps=results,
            final_output=final_output,
            tool_calls=total_tool_calls,
            iterations=total_iterations,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
        )

    # -- one step ---------------------------------------------------------
    async def _run_step(
        self,
        step: PlanStep,
        working: list[ChatMessage],
        context: ToolContext,
        token: CancellationToken,
        limits: ExecutionLimits,
        remaining_tools: int,
        emit: EventSink,
    ) -> tuple[StepResult, list[ChatMessage], int]:
        started = time.perf_counter()
        messages = list(working)
        messages.append(ChatMessage(role="user", content=self._step_instruction(step)))

        tool_schemas = self.registry.openai_schemas() if self.registry.names() else None
        captured: list[CapturedToolCall] = []
        used_tools = 0
        iterations = 0
        final_text = ""
        status = StepStatus.RUNNING
        error: str | None = None

        for iterations in range(1, limits.max_iterations_per_step + 1):
            token.raise_if_cancelled()
            response = await self._call_model(messages, tool_schemas, token, limits)
            messages.append(
                ChatMessage(
                    role="assistant",
                    content=response.content or "",
                    tool_calls=response.tool_calls,
                )
            )

            if not response.tool_calls:
                final_text = (response.content or "").strip()
                status = StepStatus.DONE
                break

            for call in response.tool_calls:
                token.raise_if_cancelled()
                await emit(
                    ExecutorEvent(
                        "tool_call",
                        call.function.name,
                        {"step_id": step.id, "tool": call.function.name},
                    )
                )
                if remaining_tools - used_tools <= 0:
                    observation = "ERROR: tool-call budget for this run is exhausted."
                    captured.append(
                        CapturedToolCall(
                            id=call.id,
                            name=call.function.name,
                            arguments=parse_arguments(call.function.arguments),
                            ok=False,
                            error=observation,
                        )
                    )
                else:
                    captured_call, observation = await self._execute_tool_call(
                        call, context, token, emit
                    )
                    captured.append(captured_call)
                    used_tools += 1
                await emit(
                    ExecutorEvent(
                        "tool_result",
                        observation[:2000],
                        {
                            "step_id": step.id,
                            "tool": call.function.name,
                            "ok": captured[-1].ok,
                        },
                    )
                )
                messages.append(
                    ChatMessage(
                        role="tool",
                        tool_call_id=call.id,
                        name=captured[-1].name,
                        content=observation,
                    )
                )
        else:
            status = StepStatus.FAILED
            error = (
                f"Step exceeded the maximum of {limits.max_iterations_per_step} "
                "iterations without finishing."
            )

        result = StepResult(
            step_id=step.id,
            description=step.description,
            status=status,
            output=final_text,
            tool_calls=captured,
            iterations=iterations,
            error=error,
            duration_ms=round((time.perf_counter() - started) * 1000, 1),
        )
        return result, messages, used_tools

    # -- helpers ----------------------------------------------------------
    def _step_instruction(self, step: PlanStep) -> str:
        expected = step.expected_output or "a clear, self-contained result for this step"
        return (
            f"Execute step '{step.id}': {step.description}\n"
            f"Expected output: {expected}.\n"
            "Use the available tools when they help. When the step is complete, "
            "reply with the result and do not call any more tools."
        )

    async def _call_model(
        self,
        messages: list[ChatMessage],
        tool_schemas: list[dict] | None,
        token: CancellationToken,
        limits: ExecutionLimits,
    ):
        attempts = limits.max_model_retries + 1
        for attempt in range(attempts):
            token.raise_if_cancelled()
            try:
                return await self.manager.chat(
                    ChatRequest(
                        messages=messages,
                        provider=self.provider,
                        model=self.model,
                        tools=tool_schemas,
                        tool_choice="auto" if tool_schemas else None,
                        task=self.task,
                        temperature=0.2,
                    )
                )
            except ProviderError as exc:
                if exc.retryable and attempt < attempts - 1:
                    self.logger.warning(
                        "Model call failed (retryable), retrying: %s", exc.message
                    )
                    await asyncio.sleep(min(2.0, 0.5 * (2**attempt)))
                    continue
                raise

    async def _execute_tool_call(
        self,
        call: ToolCall,
        context: ToolContext,
        token: CancellationToken,
        emit: EventSink,
    ) -> tuple[CapturedToolCall, str]:
        """Run one tool call through the shared controlled pipeline.

        Everything (validation, permission/risk assessment, approval, bounded
        execution, output validation and auditing) happens inside
        :meth:`ToolRunner.run_call`; approval/denial events are bridged to the
        executor's event stream so clients can render them.
        """
        name = call.function.name
        arguments = parse_arguments(call.function.arguments)

        async def bridge(type_: str, message: str, data: dict) -> None:
            await emit(ExecutorEvent(type_, message, data))

        outcome = await self.runner.run_call(
            name,
            arguments,
            context=context,
            token=token,
            on_event=bridge,
        )

        captured = CapturedToolCall(
            id=call.id,
            name=outcome.name,
            arguments=outcome.arguments,
            ok=outcome.ok,
            output=outcome.output,
            error=outcome.error,
            latency_ms=outcome.latency_ms,
            denied=outcome.denied,
        )
        return captured, outcome.observation()
