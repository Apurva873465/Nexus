"""Tests for the planning engine and its deterministic fallbacks."""

from __future__ import annotations

import asyncio

from core.llm.jsonx import extract_json
from core.planner.planner import TaskPlanner
from core.planner.schemas import (
    Plan,
    PlanStep,
    TaskClassification,
    TaskComplexity,
    TaskType,
    TaskUnderstanding,
)


def run(coro):
    return asyncio.run(coro)


def marker(request) -> str:
    return request.messages[0].content


def make_handler(
    chat_response, *, understanding=None, classification=None, decomposition=None
):
    """Build a manager handler that answers each planning pass by its prompt."""

    def handler(request):
        system = marker(request)
        if "Restate the user's request" in system:
            return chat_response(understanding or "")
        if "task router" in system:
            return chat_response(classification or "")
        if "decomposition engine" in system:
            return chat_response(decomposition or "")
        raise AssertionError(f"unexpected system prompt: {system[:40]!r}")

    return handler


def test_extract_json_variants():
    assert extract_json('{"a": 1}') == {"a": 1}
    assert extract_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extract_json('Here you go: {"a": 1} thanks') == {"a": 1}
    assert extract_json("no json at all") is None
    assert extract_json("") is None


def test_plan_happy_path(scripted_manager, chat_response):
    manager = scripted_manager(
        handler=make_handler(
            chat_response,
            understanding='{"goal": "Compute the sum", "constraints": ["be exact"], "requires_tools": true}',
            classification='{"task_type": "action", "complexity": "compound", "risk": "low", "needs_planning": true}',
            decomposition=(
                '{"goal": "Compute the sum", "steps": ['
                '{"id": "s1", "description": "Add the numbers", "expected_output": "the sum",'
                ' "suggested_tools": ["calculate"], "depends_on": []}], "notes": "n"}'
            ),
        )
    )
    planner = TaskPlanner(manager)
    result = run(planner.plan("add 2 and 3", tools_block="- calculate: do math"))

    assert result.understanding.goal == "Compute the sum"
    assert result.understanding.constraints == ["be exact"]
    assert result.classification.task_type is TaskType.ACTION
    assert result.classification.complexity is TaskComplexity.COMPOUND
    assert [s.id for s in result.plan.steps] == ["s1"]
    assert result.plan.steps[0].suggested_tools == ["calculate"]

    # The decomposition prompt must contain the injected tool block.
    decomp = next(r for r in manager.requests if "decomposition engine" in marker(r))
    assert "- calculate: do math" in marker(decomp)


def test_understanding_fallback_on_bad_json(scripted_manager, chat_response):
    manager = scripted_manager(
        handler=make_handler(chat_response, understanding="not json at all")
    )
    planner = TaskPlanner(manager)
    understanding = run(planner.understand("do the thing"))
    assert understanding.goal == "do the thing"
    assert understanding.requires_tools is True


def test_classification_defaults_on_bad_json(scripted_manager, chat_response):
    manager = scripted_manager(
        handler=make_handler(chat_response, classification="garbage")
    )
    planner = TaskPlanner(manager)
    classification = run(planner.classify(TaskUnderstanding(goal="x")))
    assert classification.task_type is TaskType.OTHER
    assert classification.complexity is TaskComplexity.SIMPLE


def test_classification_coerces_unknown_enum_values(scripted_manager, chat_response):
    manager = scripted_manager(
        handler=make_handler(
            chat_response,
            classification='{"task_type": "nonsense", "complexity": "huge", "needs_planning": false}',
        )
    )
    planner = TaskPlanner(manager)
    classification = run(planner.classify(TaskUnderstanding(goal="x")))
    assert classification.task_type is TaskType.OTHER
    assert classification.complexity is TaskComplexity.COMPOUND
    assert classification.needs_planning is False


def test_decompose_fallback_single_step(scripted_manager, chat_response):
    manager = scripted_manager(
        handler=make_handler(chat_response, decomposition="no json")
    )
    planner = TaskPlanner(manager)
    plan = run(
        planner.decompose(
            TaskUnderstanding(goal="Do everything"),
            TaskClassification(),
            tools_block="(none)",
        )
    )
    assert len(plan.steps) == 1
    assert plan.steps[0].id == "s1"
    assert plan.steps[0].description == "Do everything"


def test_decompose_skips_steps_without_description(scripted_manager, chat_response):
    manager = scripted_manager(
        handler=make_handler(
            chat_response,
            decomposition=(
                '{"goal": "g", "steps": ['
                '{"id": "s1", "expected_output": "x"},'
                '{"id": "s2", "description": "real step"}], "notes": ""}'
            ),
        )
    )
    planner = TaskPlanner(manager)
    plan = run(
        planner.decompose(
            TaskUnderstanding(goal="g"), TaskClassification(), tools_block="(none)"
        )
    )
    assert [s.id for s in plan.steps] == ["s2"]


def test_plan_summary_and_helpers():
    plan = Plan(
        goal="g",
        steps=[PlanStep(id="s1", description="first", suggested_tools=["calculate"])],
        notes="note",
    )
    assert plan.is_empty is False
    assert plan.step("s1").description == "first"
    assert plan.step("s9") is None
    summary = plan.summary()
    assert "[s1] first (tools: calculate)" in summary
    assert "Notes: note" in summary
