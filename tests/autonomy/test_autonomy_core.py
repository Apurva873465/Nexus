"""Phase 13 core tests: message bus, specialists, coordination and workflows."""

from __future__ import annotations

import asyncio

from core.autonomy.bus import MessageBus
from core.autonomy.coordinator import AgentCoordinator
from core.autonomy.schemas import AgentRole, WorkflowDefinition, WorkflowStep
from core.autonomy.workflows import WorkflowLibrary, WorkflowRunner


# --------------------------------------------------------------------------
# message bus
# --------------------------------------------------------------------------
def test_message_bus_publish_and_filters(bus):
    bus.publish("coordinator", "goal", "do x")
    bus.publish("research", "result:research", "found y", data={"k": 1})
    assert len(bus) == 2
    assert [m.sender for m in bus.messages(topic="goal")] == ["coordinator"]
    assert [m.content for m in bus.messages(sender="research")] == ["found y"]
    assert bus.latest("result:research").content == "found y"
    assert bus.latest("missing") is None
    assert "found y" in bus.transcript()
    bus.clear()
    assert len(bus) == 0


def test_message_bus_history_is_bounded():
    bus = MessageBus(history_limit=2)
    for i in range(4):
        bus.publish("a", "t", str(i))
    assert [m.content for m in bus.messages()] == ["2", "3"]


# --------------------------------------------------------------------------
# specialists
# --------------------------------------------------------------------------
def test_specialist_registry(specialists):
    roles = {spec.role for spec in specialists.list()}
    assert roles == {
        AgentRole.GENERAL,
        AgentRole.RESEARCH,
        AgentRole.CODING,
        AgentRole.MEDIA,
        AgentRole.QUALITY,
    }
    assert specialists.has(AgentRole.RESEARCH)
    assert specialists.get(AgentRole.CODING).name == "Coding Agent"


# --------------------------------------------------------------------------
# planning
# --------------------------------------------------------------------------
def test_plan_delegations_detects_roles(coordinator):
    plan = coordinator.plan_delegations("Research the topic then write the code")
    assert [d.role for d in plan] == [AgentRole.RESEARCH, AgentRole.CODING]


def test_plan_delegations_general_fallback(coordinator):
    plan = coordinator.plan_delegations("Say hello to the user")
    assert [d.role for d in plan] == [AgentRole.GENERAL]


def test_plan_delegations_empty(coordinator):
    assert coordinator.plan_delegations("   ") == []


def test_plan_delegations_respects_max(dispatcher):
    coordinator = AgentCoordinator(dispatcher, max_delegations=1)
    plan = coordinator.plan_delegations("research a then code b then make an image")
    assert len(plan) == 1


# --------------------------------------------------------------------------
# coordination
# --------------------------------------------------------------------------
def test_coordinate_success(coordinator, bus):
    result = asyncio.run(coordinator.coordinate("Research AI then write code"))
    assert result.status == "completed"
    assert result.completed is True
    assert [r.role for r in result.results] == [AgentRole.RESEARCH, AgentRole.CODING]
    assert result.issues == []
    assert "Research agent" in result.output
    assert bus.latest("goal") is not None


def test_coordinate_no_delegations(coordinator):
    result = asyncio.run(coordinator.coordinate(""))
    assert result.status == "failed"
    assert result.completed is False
    assert result.issues


def test_coordinate_flags_missing_output(fake_dispatcher):
    coordinator = AgentCoordinator(fake_dispatcher(empty_roles={AgentRole.GENERAL}))
    result = asyncio.run(coordinator.coordinate("do something general"))
    assert result.completed is False
    assert any("no output" in issue for issue in result.issues)
    assert result.status == "partial"


def test_coordinate_reports_failed_specialist(fake_dispatcher):
    coordinator = AgentCoordinator(fake_dispatcher(failing_roles={AgentRole.RESEARCH}))
    result = asyncio.run(coordinator.coordinate("research this"))
    assert result.completed is False
    assert any("simulated failure" in issue for issue in result.issues)


def test_coordinate_uses_custom_quality_checker(dispatcher):
    async def checker(goal, results):
        return False, ["custom issue"], "custom summary"

    coordinator = AgentCoordinator(dispatcher, quality_checker=checker)
    result = asyncio.run(coordinator.coordinate("research this"))
    assert result.completed is False
    assert result.issues == ["custom issue"]
    assert result.quality_summary == "custom summary"


# --------------------------------------------------------------------------
# workflow library
# --------------------------------------------------------------------------
def test_workflow_library_builtins(library):
    ids = {w.id for w in library.list()}
    assert {"research-report", "code-and-test", "media-pipeline", "full-package"} <= ids
    assert library.get("research-report").name == "Research report"
    assert library.get("ghost") is None
    assert [w.id for w in library.search("coding")] == ["code-and-test"]
    assert library.search("") == library.list()


def test_workflow_library_add_remove(library):
    definition = WorkflowDefinition(
        id="custom",
        name="Custom",
        steps=[WorkflowStep(id="s", role=AgentRole.GENERAL, instruction="x")],
    )
    assert library.add(definition) is definition
    assert library.get("custom") is definition
    assert library.remove("custom") is True
    assert library.remove("custom") is False


# --------------------------------------------------------------------------
# workflow runner
# --------------------------------------------------------------------------
def test_workflow_runner_unknown(workflow_runner):
    run = asyncio.run(workflow_runner.run("ghost"))
    assert run.status == "failed"
    assert run.completed is False
    assert run.issues


def test_workflow_runner_research_report(workflow_runner):
    run = asyncio.run(workflow_runner.run("research-report"))
    assert run.completed is True
    assert [s.role for s in run.steps] == [AgentRole.RESEARCH, AgentRole.GENERAL]
    assert "Research report" in run.output


def test_workflow_runner_honours_dependencies(workflow_runner):
    run = asyncio.run(workflow_runner.run("full-package"))
    assert [s.role for s in run.steps] == [
        AgentRole.RESEARCH,
        AgentRole.CODING,
        AgentRole.MEDIA,
        AgentRole.QUALITY,
    ]
    assert run.completed is True


def test_workflow_runner_reports_failures(library, fake_dispatcher):
    runner = WorkflowRunner(fake_dispatcher(failing_roles={AgentRole.CODING}), library=library)
    run = asyncio.run(runner.run("code-and-test"))
    assert run.completed is False
    assert any("simulated failure" in issue for issue in run.issues)
