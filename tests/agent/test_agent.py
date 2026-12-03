"""Tests for the agent brain (orchestration, verification, cancellation)."""

from __future__ import annotations

import asyncio
import json

import pytest

from core.agent.brain import Agent, RunRegistry
from core.agent.context import ConversationContext
from core.agent.schemas import AgentRequest, AgentStatus
from core.agent.verifier import Verifier
from core.executor.schemas import ExecutionLimits
from core.llm.errors import ProviderError
from core.llm.schemas import ToolCall, ToolCallFunction
from core.runtime import CancellationToken


def run(coro):
    return asyncio.run(coro)


def build_handler(chat_response, *, final="The answer is 42.", completed=True, use_tool=True):
    """A manager handler that drives the full agent pipeline."""
    state = {"executor_calls": 0}

    def handler(request):
        system = request.messages[0].content
        if "Restate the user's request" in system:
            return chat_response(
                json.dumps({"goal": "Compute 6*7", "requires_tools": True})
            )
        if "task router" in system:
            return chat_response(
                json.dumps(
                    {
                        "task_type": "action",
                        "complexity": "simple",
                        "risk": "low",
                        "needs_planning": True,
                    }
                )
            )
        if "decomposition engine" in system:
            return chat_response(
                json.dumps(
                    {
                        "goal": "Compute 6*7",
                        "steps": [
                            {
                                "id": "s1",
                                "description": "Multiply 6 and 7",
                                "expected_output": "42",
                                "suggested_tools": ["calculate"],
                            }
                        ],
                    }
                )
            )
        if "completion verifier" in system:
            return chat_response(
                json.dumps({"completed": completed, "summary": "Done: 42", "issues": []})
            )
        # An executor model call carries the tool schemas.
        state["executor_calls"] += 1
        if use_tool and state["executor_calls"] == 1:
            return chat_response(
                tool_calls=[
                    ToolCall(
                        id="c1",
                        function=ToolCallFunction(
                            name="calculate", arguments='{"expression": "6*7"}'
                        ),
                    )
                ]
            )
        return chat_response(content=final)

    return handler


def make_agent(manager, tmp_path, **kwargs) -> Agent:
    return Agent(manager, workspace_root=tmp_path, **kwargs)


# --------------------------------------------------------------------------
# full pipeline
# --------------------------------------------------------------------------
def test_agent_completes_task_using_a_tool(tmp_path, scripted_manager, chat_response):
    agent = make_agent(scripted_manager(handler=build_handler(chat_response)), tmp_path)
    result = run(agent.run(AgentRequest(message="What is 6*7?")))

    assert result.status is AgentStatus.COMPLETED
    assert result.output == "The answer is 42."
    assert result.goal == "Compute 6*7"
    assert result.tool_calls == 1
    assert result.completed is True
    assert [s.id for s in result.plan] == ["s1"]

    step = result.steps[0]
    assert step.tool_calls[0].ok is True
    assert "42" in step.tool_calls[0].output  # the calculate tool actually ran


def test_agent_emits_progress_events(tmp_path, scripted_manager, chat_response):
    agent = make_agent(scripted_manager(handler=build_handler(chat_response)), tmp_path)
    collected = []

    async def on_event(event):
        collected.append(event)

    result = run(
        agent.run(AgentRequest(message="What is 6*7?"), on_event=on_event)
    )
    types = [e.type for e in result.events]
    assert "understanding" in types
    assert "classification" in types
    assert "plan" in types
    assert "verification" in types
    assert types[-1] == "final"
    assert result.events == collected


def test_agent_partial_when_verification_fails(tmp_path, scripted_manager, chat_response):
    handler = build_handler(chat_response, completed=False)
    agent = make_agent(scripted_manager(handler=handler), tmp_path)
    result = run(agent.run(AgentRequest(message="What is 6*7?")))

    assert result.status is AgentStatus.PARTIAL
    assert result.completed is False
    assert result.output == "The answer is 42."


def test_agent_prefers_direct_answer_when_no_planning_needed(
    tmp_path, scripted_manager, chat_response
):
    def handler(request):
        system = request.messages[0].content
        if "Restate the user's request" in system:
            return chat_response(
                json.dumps({"goal": "Say hi", "requires_tools": False})
            )
        if "task router" in system:
            return chat_response(
                json.dumps(
                    {"task_type": "chat", "complexity": "simple", "needs_planning": False}
                )
            )
        if "completion verifier" in system:
            return chat_response(
                json.dumps({"completed": True, "summary": "Said hi.", "issues": []})
            )
        return chat_response(content="Hi there!")

    agent = make_agent(scripted_manager(handler=handler), tmp_path)
    result = run(agent.run(AgentRequest(message="hi")))
    assert result.status is AgentStatus.COMPLETED
    assert result.output == "Hi there!"
    assert result.tool_calls == 0


# --------------------------------------------------------------------------
# failure handling
# --------------------------------------------------------------------------
def test_agent_reports_provider_error(tmp_path, scripted_manager):
    def handler(request):
        raise ProviderError("upstream exploded", provider="test", retryable=False)

    agent = make_agent(scripted_manager(handler=handler), tmp_path)
    result = run(agent.run(AgentRequest(message="do it")))
    assert result.status is AgentStatus.FAILED
    assert "upstream exploded" in (result.error or "")
    assert any(e.type == "error" for e in result.events)


def test_agent_times_out(tmp_path, scripted_manager, chat_response):
    async def handler(request):
        await asyncio.sleep(1.0)
        return chat_response(content="too late")

    agent = make_agent(
        scripted_manager(handler=handler),
        tmp_path,
        limits=ExecutionLimits(timeout_seconds=0.05),
    )
    result = run(agent.run(AgentRequest(message="slow task")))
    assert result.status is AgentStatus.FAILED
    assert "timed out" in (result.error or "").lower()


# --------------------------------------------------------------------------
# cancellation primitives
# --------------------------------------------------------------------------
def test_run_registry_register_and_cancel():
    registry = RunRegistry()
    token = CancellationToken()
    registry.register("r1", token)
    assert registry.active() == ["r1"]
    assert registry.cancel("r1") is True
    assert token.cancelled is True
    assert registry.cancel("missing") is False
    registry.unregister("r1")
    assert registry.active() == []


def test_agent_cancel_unknown_run(tmp_path, scripted_manager, chat_response):
    agent = make_agent(scripted_manager(handler=build_handler(chat_response)), tmp_path)
    assert agent.cancel("nope") is False


def test_cancellation_token_raises():
    from core.runtime import AgentCancelled

    token = CancellationToken()
    token.raise_if_cancelled()  # no-op when not cancelled
    token.cancel()
    with pytest.raises(AgentCancelled):
        token.raise_if_cancelled()


# --------------------------------------------------------------------------
# supporting components
# --------------------------------------------------------------------------
def test_system_prompt_lists_tools(tmp_path, scripted_manager, chat_response):
    agent = make_agent(scripted_manager(handler=build_handler(chat_response)), tmp_path)
    assert "calculate" in agent.system_prompt
    assert "Nexus" in agent.system_prompt


def test_conversation_context_trims_history():
    context = ConversationContext("system prompt", max_chars=10)
    context.add_user("a" * 8)
    context.add_assistant("b" * 8)
    messages = context.messages(user_message="hi")
    assert messages[0].role == "system"
    assert messages[-1].content == "hi"
    # The oldest, over-budget turn is dropped.
    assert all(m.content != "a" * 8 for m in messages)


def test_verifier_heuristic_fallback(scripted_manager, chat_response):
    manager = scripted_manager(
        responses=[chat_response(content="not json"), chat_response(content="still not json")]
    )
    verifier = Verifier(manager)

    with_results = run(
        verifier.verify(goal="g", plan_summary="p", results="[s1] done: 42")
    )
    assert with_results.completed is True

    empty = run(verifier.verify(goal="g", plan_summary="p", results=""))
    assert empty.completed is False


def test_verifier_parses_model_json(scripted_manager, chat_response):
    manager = scripted_manager(
        responses=[
            chat_response(
                json.dumps({"completed": False, "summary": "Closer", "issues": ["missing x"]})
            )
        ]
    )
    verifier = Verifier(manager)
    result = run(verifier.verify(goal="g", plan_summary="p", results="[s1] done"))
    assert result.completed is False
    assert result.summary == "Closer"
    assert result.issues == ["missing x"]
