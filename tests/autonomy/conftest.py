"""Shared fixtures for the Phase 13 autonomy tests.

The autonomy layer is mostly self-contained (bus, jobs, scheduler, diagnostics,
marketplace, plugins, remote), so most fixtures build the pieces directly. The
``studio`` fixture builds the real :class:`AutonomyStudio` over a scripted
manager but swaps in a deterministic :class:`FakeDispatcher`, so coordination
and workflow tests never touch the network.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from core.agent.brain import Agent
from core.autonomy.bus import MessageBus
from core.autonomy.coordinator import AgentCoordinator
from core.autonomy.diagnostics import Diagnoser, RepairCycle
from core.autonomy.jobs import JobManager, JobStore
from core.autonomy.remote import RemoteAccess
from core.autonomy.scheduler import ScheduleStore, WorkflowScheduler
from core.autonomy.schemas import AgentRole, SpecialistResult
from core.autonomy.specialists import SpecialistRegistry
from core.autonomy.studio import AutonomyStudio
from core.autonomy.workflows import WorkflowLibrary, WorkflowRunner
from core.execution.runtime import ToolRuntime
from core.llm.schemas import ChatResponse
from core.tools.base import ToolContext


class FakeDispatcher:
    """A deterministic :class:`Dispatcher` stand-in (no LLM, no network)."""

    def __init__(
        self,
        *,
        failing_roles: set[AgentRole] | None = None,
        empty_roles: set[AgentRole] | None = None,
    ) -> None:
        self.calls: list[tuple[AgentRole, str]] = []
        self.failing_roles = set(failing_roles or ())
        self.empty_roles = set(empty_roles or ())

    async def dispatch(self, spec, instruction, *, history=None, provider=None, model=None):
        self.calls.append((spec.role, instruction))
        if spec.role in self.failing_roles:
            return SpecialistResult(
                role=spec.role,
                instruction=instruction,
                status="failed",
                output="",
                error="simulated failure",
            )
        if spec.role in self.empty_roles:
            return SpecialistResult(
                role=spec.role, instruction=instruction, status="completed", output=""
            )
        return SpecialistResult(
            role=spec.role,
            instruction=instruction,
            status="completed",
            output=f"{spec.role.value} result for: {instruction}",
            tool_calls=1,
        )


@pytest.fixture
def bus() -> MessageBus:
    return MessageBus()


@pytest.fixture
def specialists() -> SpecialistRegistry:
    return SpecialistRegistry()


@pytest.fixture
def fake_dispatcher():
    """Factory for :class:`FakeDispatcher` instances (custom role behaviour)."""
    return FakeDispatcher


@pytest.fixture
def dispatcher() -> FakeDispatcher:
    return FakeDispatcher()


@pytest.fixture
def coordinator(dispatcher, bus, specialists) -> AgentCoordinator:
    return AgentCoordinator(dispatcher, specialists=specialists, bus=bus)


@pytest.fixture
def library() -> WorkflowLibrary:
    return WorkflowLibrary()


@pytest.fixture
def workflow_runner(dispatcher, library, specialists, bus) -> WorkflowRunner:
    return WorkflowRunner(dispatcher, specialists=specialists, library=library, bus=bus)


@pytest.fixture
def diagnoser() -> Diagnoser:
    return Diagnoser()


@pytest.fixture
def repair(diagnoser) -> RepairCycle:
    return RepairCycle(diagnoser, max_attempts=3)


@pytest.fixture
def jobs() -> JobManager:
    return JobManager()


@pytest.fixture
def scheduler(jobs) -> WorkflowScheduler:
    async def runner(workflow_id: str, progress) -> dict:
        progress(f"ran {workflow_id}")
        return {"workflow_id": workflow_id, "status": "completed"}

    return WorkflowScheduler(jobs, runner, tick_seconds=0.01)


@pytest.fixture
def studio(tmp_path, scripted_manager, dispatcher) -> AutonomyStudio:
    manager = scripted_manager(
        handler=lambda request: ChatResponse(provider="scripted", model="m", content="ok")
    )
    agent = Agent(manager, workspace_root=tmp_path)
    (tmp_path / "skills").mkdir(exist_ok=True)
    (tmp_path / "catalog").mkdir(exist_ok=True)
    (tmp_path / "plugins").mkdir(exist_ok=True)
    studio = AutonomyStudio(
        agent,
        workspace_root=tmp_path,
        skills_dir=tmp_path / "skills",
        catalog_dir=tmp_path / "catalog",
        plugins_dir=tmp_path / "plugins",
        jobs_store=JobStore(tmp_path / "jobs.json"),
        schedules_store=ScheduleStore(tmp_path / "schedules.json"),
        remote=RemoteAccess(),
    )
    # Keep coordination/workflow execution deterministic (no LLM calls).
    studio.coordinator.dispatcher = dispatcher
    studio.workflow_runner.dispatcher = dispatcher
    return studio


@pytest.fixture
def autonomy_context(tmp_path: Path, studio: AutonomyStudio) -> ToolContext:
    runtime = ToolRuntime(autonomy=studio)
    return ToolContext(
        workspace_root=tmp_path, run_id="autonomy-test", metadata={"runtime": runtime}
    )
