"""Tests for the multi-step executor (tool calling, limits, recovery)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from core.executor.executor import Executor
from core.executor.schemas import ExecutionLimits, ExecutorEvent, StepStatus
from core.llm.errors import ProviderError, ProviderRateLimitError
from core.llm.schemas import ChatMessage, ToolCall, ToolCallFunction
from core.permissions.base import PermissionLevel
from core.permissions.policy import AllowAllPolicy, DefaultPolicy, DenyAllPolicy
from core.planner.schemas import Plan, PlanStep
from core.runtime import AgentCancelled, CancellationToken
from core.tools.base import Tool, ToolContext, ToolResult
from core.tools.errors import ToolExecutionError, ToolValidationError
from core.tools.registry import ToolRegistry


def run(coro):
    return asyncio.run(coro)


def tool_call(name: str, arguments: str = "{}", call_id: str = "c1") -> ToolCall:
    return ToolCall(id=call_id, function=ToolCallFunction(name=name, arguments=arguments))


# --------------------------------------------------------------------------
# test tools
# --------------------------------------------------------------------------
class EchoTool(Tool):
    name = "echo"
    description = "Echo text."
    parameters = {
        "type": "object",
        "properties": {"text": {"type": "string"}},
        "required": ["text"],
    }
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments, context):
        return ToolResult.success(str(arguments.get("text", "")))


class FlakyTool(Tool):
    name = "flaky"
    description = "Fails once, then succeeds."
    parameters = {"type": "object", "properties": {}}
    permission_level = PermissionLevel.SAFE

    def __init__(self) -> None:
        self.calls = 0

    async def run(self, arguments, context):
        self.calls += 1
        if self.calls == 1:
            raise ToolExecutionError("transient failure", retryable=True)
        return ToolResult.success("recovered")


class StrictTool(Tool):
    name = "strict"
    description = "Always rejects its arguments."
    parameters = {"type": "object", "properties": {}}
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments, context):
        raise ToolValidationError("missing required field")


def single_step_plan(description: str = "Do the thing") -> Plan:
    return Plan(
        goal="goal",
        steps=[PlanStep(id="s1", description=description, expected_output="result")],
    )


def two_step_plan() -> Plan:
    return Plan(
        goal="goal",
        steps=[
            PlanStep(id="s1", description="first"),
            PlanStep(id="s2", description="second"),
        ],
    )


def make_executor(manager, tools=None, policy=None, *, limits=None) -> Executor:
    registry = ToolRegistry()
    for tool in tools if tools is not None else [EchoTool()]:
        registry.register(tool)
    return Executor(
        manager,
        registry,
        policy or AllowAllPolicy(),
        limits=limits or ExecutionLimits(),
    )


MESSAGES = [
    ChatMessage(role="system", content="You are Nexus."),
    ChatMessage(role="user", content="please do it"),
]
CONTEXT = ToolContext(workspace_root=Path("."), run_id="run-1")


# --------------------------------------------------------------------------
# happy path
# --------------------------------------------------------------------------
def test_execute_plan_with_tool_then_answer(scripted_manager, chat_response):
    responses = [
        chat_response(tool_calls=[tool_call("echo", '{"text": "hi"}')]),
        chat_response(content="All done."),
    ]
    executor = make_executor(scripted_manager(responses=responses))
    events: list[ExecutorEvent] = []

    async def collect(event):
        events.append(event)

    outcome = run(
        executor.execute_plan(
            single_step_plan(), messages=MESSAGES, context=CONTEXT, on_event=collect
        )
    )

    assert outcome.status is StepStatus.DONE
    assert outcome.final_output == "All done."
    assert outcome.tool_calls == 1
    step = outcome.steps[0]
    assert step.tool_calls[0].ok is True
    assert step.tool_calls[0].output == "hi"
    assert step.iterations == 2

    event_types = [e.type for e in events]
    assert event_types[0] == "step_start"
    assert "tool_call" in event_types
    assert "tool_result" in event_types
    assert event_types[-1] == "step_done"


def test_execute_plan_direct_answer_without_tools(scripted_manager, chat_response):
    executor = make_executor(
        scripted_manager(responses=[chat_response(content="Just an answer.")])
    )
    outcome = run(
        executor.execute_plan(single_step_plan(), messages=MESSAGES, context=CONTEXT)
    )
    assert outcome.status is StepStatus.DONE
    assert outcome.final_output == "Just an answer."
    assert outcome.tool_calls == 0


# --------------------------------------------------------------------------
# permissions
# --------------------------------------------------------------------------
def test_denied_tool_is_not_run(scripted_manager, chat_response):
    responses = [
        chat_response(tool_calls=[tool_call("echo", '{"text": "hi"}')]),
        chat_response(content="Adapted."),
    ]
    executor = make_executor(
        scripted_manager(responses=responses), policy=DenyAllPolicy()
    )
    outcome = run(
        executor.execute_plan(single_step_plan(), messages=MESSAGES, context=CONTEXT)
    )
    captured = outcome.steps[0].tool_calls[0]
    assert captured.ok is False
    assert captured.denied is True
    assert "deny" in (captured.error or "").lower()
    assert outcome.status is StepStatus.DONE


def test_default_policy_requires_approval_for_high_risk(scripted_manager, chat_response):
    class DangerTool(Tool):
        name = "danger"
        description = "risky"
        parameters = {"type": "object", "properties": {}}
        permission_level = PermissionLevel.CRITICAL

        async def run(self, arguments, context):  # pragma: no cover - must not run
            raise AssertionError("danger tool must not run without approval")

    responses = [
        chat_response(tool_calls=[tool_call("danger")]),
        chat_response(content="Cannot run that."),
    ]
    executor = make_executor(
        scripted_manager(responses=responses),
        tools=[DangerTool()],
        policy=DefaultPolicy(),
    )
    outcome = run(
        executor.execute_plan(single_step_plan(), messages=MESSAGES, context=CONTEXT)
    )
    captured = outcome.steps[0].tool_calls[0]
    assert captured.ok is False
    assert captured.denied is False
    assert "require_approval" in (captured.error or "")


# --------------------------------------------------------------------------
# error handling
# --------------------------------------------------------------------------
def test_unknown_tool_observation(scripted_manager, chat_response):
    responses = [
        chat_response(tool_calls=[tool_call("ghost")]),
        chat_response(content="No such tool."),
    ]
    executor = make_executor(scripted_manager(responses=responses))
    outcome = run(
        executor.execute_plan(single_step_plan(), messages=MESSAGES, context=CONTEXT)
    )
    captured = outcome.steps[0].tool_calls[0]
    assert captured.ok is False
    assert "unknown tool" in (captured.error or "").lower()


def test_tool_validation_error_observation(scripted_manager, chat_response):
    responses = [
        chat_response(tool_calls=[tool_call("strict")]),
        chat_response(content="Fixed."),
    ]
    executor = make_executor(
        scripted_manager(responses=responses), tools=[StrictTool()]
    )
    outcome = run(
        executor.execute_plan(single_step_plan(), messages=MESSAGES, context=CONTEXT)
    )
    captured = outcome.steps[0].tool_calls[0]
    assert captured.ok is False
    assert "invalid arguments" in (captured.error or "")


def test_tool_retry_on_retryable_error(scripted_manager, chat_response):
    tool = FlakyTool()
    responses = [
        chat_response(tool_calls=[tool_call("flaky")]),
        chat_response(content="Recovered."),
    ]
    executor = make_executor(
        scripted_manager(responses=responses),
        tools=[tool],
        limits=ExecutionLimits(max_tool_retries=1),
    )
    outcome = run(
        executor.execute_plan(single_step_plan(), messages=MESSAGES, context=CONTEXT)
    )
    assert tool.calls == 2
    assert outcome.steps[0].tool_calls[0].ok is True
    assert outcome.steps[0].tool_calls[0].output == "recovered"


def test_model_retry_on_retryable_error(scripted_manager, chat_response):
    state = {"calls": 0}

    def handler(request):
        state["calls"] += 1
        if state["calls"] == 1:
            raise ProviderRateLimitError("rate limited")
        return chat_response(content="On the second try.")

    executor = make_executor(
        scripted_manager(handler=handler),
        limits=ExecutionLimits(max_model_retries=1),
    )
    outcome = run(
        executor.execute_plan(single_step_plan(), messages=MESSAGES, context=CONTEXT)
    )
    assert outcome.status is StepStatus.DONE
    assert outcome.final_output == "On the second try."
    assert state["calls"] == 2


def test_non_retryable_model_error_propagates(scripted_manager):
    def handler(request):
        raise ProviderError("hard failure", provider="test", retryable=False)

    executor = make_executor(scripted_manager(handler=handler))
    with pytest.raises(ProviderError):
        run(
            executor.execute_plan(
                single_step_plan(), messages=MESSAGES, context=CONTEXT
            )
        )


# --------------------------------------------------------------------------
# limits
# --------------------------------------------------------------------------
def test_iteration_limit_fails_step(scripted_manager, chat_response):
    # Never emits a final answer, so the loop exhausts its iterations.
    executor = make_executor(
        scripted_manager(handler=lambda req: chat_response(tool_calls=[tool_call("echo")])),
        limits=ExecutionLimits(max_iterations_per_step=2),
    )
    outcome = run(
        executor.execute_plan(single_step_plan(), messages=MESSAGES, context=CONTEXT)
    )
    assert outcome.status is StepStatus.FAILED
    assert outcome.steps[0].iterations == 2
    assert "iterations" in (outcome.steps[0].error or "")


def test_failed_step_skips_remaining(scripted_manager, chat_response):
    executor = make_executor(
        scripted_manager(handler=lambda req: chat_response(tool_calls=[tool_call("echo")])),
        limits=ExecutionLimits(max_iterations_per_step=1),
    )
    outcome = run(
        executor.execute_plan(two_step_plan(), messages=MESSAGES, context=CONTEXT)
    )
    assert outcome.status is StepStatus.FAILED
    assert outcome.steps[0].status is StepStatus.FAILED
    assert outcome.steps[1].status is StepStatus.SKIPPED


def test_tool_call_budget_exhausted(scripted_manager, chat_response):
    responses = [
        chat_response(tool_calls=[tool_call("echo")]),
        chat_response(content="Done without the tool."),
    ]
    executor = make_executor(
        scripted_manager(responses=responses),
        limits=ExecutionLimits(max_tool_calls=0),
    )
    outcome = run(
        executor.execute_plan(single_step_plan(), messages=MESSAGES, context=CONTEXT)
    )
    captured = outcome.steps[0].tool_calls[0]
    assert captured.ok is False
    assert "budget" in (captured.error or "")


def test_max_steps_trims_plan(scripted_manager, chat_response):
    executor = make_executor(
        scripted_manager(handler=lambda req: chat_response(content="ok")),
        limits=ExecutionLimits(max_steps=1),
    )
    outcome = run(
        executor.execute_plan(two_step_plan(), messages=MESSAGES, context=CONTEXT)
    )
    assert len(outcome.steps) == 1


# --------------------------------------------------------------------------
# cancellation
# --------------------------------------------------------------------------
def test_cancellation_before_execution(scripted_manager, chat_response):
    token = CancellationToken()
    token.cancel()
    executor = make_executor(scripted_manager(responses=[chat_response(content="x")]))
    with pytest.raises(AgentCancelled):
        run(
            executor.execute_plan(
                single_step_plan(), messages=MESSAGES, context=CONTEXT, token=token
            )
        )


def test_empty_plan_produces_done_outcome(scripted_manager):
    executor = make_executor(scripted_manager(responses=[]))
    outcome = run(
        executor.execute_plan(Plan(goal="g"), messages=MESSAGES, context=CONTEXT)
    )
    assert outcome.status is StepStatus.DONE
    assert outcome.steps == []
