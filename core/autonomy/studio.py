"""The autonomy studio: the single facade over Phase 13 capabilities.

Wires the message bus, specialist registry, dispatcher, coordinator, workflow
runner, job manager, scheduler, diagnostics, marketplace, plugins and optional
remote-access gate into one cohesive object owned by the application.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Callable

from ..agent.brain import Agent
from ..llm.schemas import ChatMessage
from ..skills.loader import SkillLoader
from .bus import MessageBus
from .coordinator import AgentCoordinator, AgentDispatcher, QualityChecker
from .diagnostics import Diagnoser, RepairCycle
from .jobs import JobManager, JobStore
from .marketplace import SkillMarketplace
from .plugins import PluginLoader
from .remote import RemoteAccess
from .scheduler import ScheduleStore, WorkflowScheduler
from .schemas import CoordinationResult, JobRecord, PluginInfo
from .specialists import DEFAULT_SPECIALISTS, SpecialistRegistry
from .workflows import WorkflowLibrary, WorkflowRunner


class AutonomyStudio:
    """Facade over the advanced autonomous-agent subsystem."""

    def __init__(
        self,
        base_agent: Agent,
        *,
        workspace_root: Path | str,
        skills_dir: Path | str | None = None,
        catalog_dir: Path | str | None = None,
        plugins_dir: Path | str | None = None,
        jobs_store: JobStore | None = None,
        schedules_store: ScheduleStore | None = None,
        plugins_enabled: bool = False,
        remote: RemoteAccess | None = None,
        quality_checker: QualityChecker | None = None,
        library: WorkflowLibrary | None = None,
        tick_seconds: float = 5.0,
        logger: logging.Logger | None = None,
    ) -> None:
        self.workspace_root = Path(workspace_root)
        self.logger = logger or logging.getLogger("nexus.autonomy")
        self.bus = MessageBus()
        self.specialists = SpecialistRegistry(DEFAULT_SPECIALISTS)

        self.dispatcher = AgentDispatcher(
            base_agent, specialists=self.specialists, logger=self.logger.getChild("dispatcher")
        )
        self.coordinator = AgentCoordinator(
            self.dispatcher,
            specialists=self.specialists,
            bus=self.bus,
            quality_checker=quality_checker,
            logger=self.logger.getChild("coordinator"),
        )
        self.library = library or WorkflowLibrary()
        self.workflow_runner = WorkflowRunner(
            self.dispatcher,
            specialists=self.specialists,
            library=self.library,
            bus=self.bus,
            logger=self.logger.getChild("workflows"),
        )
        self.jobs = JobManager(jobs_store, logger=self.logger.getChild("jobs"))
        self.scheduler = WorkflowScheduler(
            self.jobs,
            self._run_workflow,
            store=schedules_store,
            tick_seconds=tick_seconds,
            logger=self.logger.getChild("scheduler"),
        )
        self.diagnoser = Diagnoser(self.logger.getChild("diagnostics"))
        self.repair = RepairCycle(self.diagnoser, logger=self.logger.getChild("repair"))

        self.marketplace = (
            SkillMarketplace(
                SkillLoader(skills_dir, logger=self.logger.getChild("skills")),
                catalog_dir,
                logger=self.logger.getChild("marketplace"),
            )
            if skills_dir is not None
            else None
        )
        self.plugins = (
            PluginLoader(plugins_dir, allow_code=plugins_enabled, logger=self.logger.getChild("plugins"))
            if plugins_dir is not None
            else None
        )
        self.remote = remote or RemoteAccess()

    # -- coordination -----------------------------------------------------
    def plan(self, message: str) -> list[dict]:
        return [d.model_dump(mode="json") for d in self.coordinator.plan_delegations(message)]

    async def coordinate(
        self, message: str, *, goal: str | None = None, history: list[ChatMessage] | None = None
    ) -> CoordinationResult:
        return await self.coordinator.coordinate(message, goal=goal, history=history)

    def submit_coordination(self, message: str, *, goal: str | None = None) -> JobRecord:
        async def factory(progress: Callable[[str], None]) -> dict:
            progress("Coordinating specialist agents…")
            result = await self.coordinate(message, goal=goal)
            progress(f"Coordination finished: {result.status}.")
            return result.model_dump(mode="json")

        return self.jobs.submit(factory, kind="coordination", label=message[:60])

    # -- workflows --------------------------------------------------------
    async def _run_workflow(self, workflow_id: str, progress: Callable[[str], None]) -> dict:
        progress(f"Starting workflow '{workflow_id}'…")
        run = await self.workflow_runner.run(workflow_id)
        progress(f"Workflow '{workflow_id}' finished: {run.status}.")
        return run.model_dump(mode="json")

    async def run_workflow(self, workflow_id: str) -> dict:
        return await self._run_workflow(workflow_id, lambda _message: None)

    def submit_workflow(self, workflow_id: str, *, label: str = "") -> JobRecord:
        async def factory(progress: Callable[[str], None]) -> dict:
            return await self._run_workflow(workflow_id, progress)

        return self.jobs.submit(factory, kind="workflow", label=label or workflow_id)

    # -- lifecycle --------------------------------------------------------
    async def start(self) -> None:
        await self.scheduler.start()

    async def stop(self) -> None:
        await self.scheduler.stop()
        await self.jobs.shutdown()

    # -- plugins ----------------------------------------------------------
    def load_plugins(self) -> list[PluginInfo]:
        """Load discovered plugins into the base agent's tool registry.

        Loading executes plugin code, so the loader refuses every plugin unless
        the plugin ecosystem was explicitly enabled.
        """
        if self.plugins is None:
            return []
        return self.plugins.load(self.dispatcher.base_agent.registry)

    # -- introspection ----------------------------------------------------
    def status(self) -> dict:
        return {
            "specialists": [
                {"role": spec.role.value, "name": spec.name, "description": spec.description}
                for spec in self.specialists.list()
            ],
            "workflows": [w.id for w in self.library.list()],
            "bus_messages": len(self.bus),
            "jobs": len(self.jobs.list()),
            "active_jobs": len(self.jobs.active()),
            "schedules": len(self.scheduler.list()),
            "scheduler_running": self.scheduler.running,
            "remote": self.remote.status().model_dump(mode="json"),
        }
