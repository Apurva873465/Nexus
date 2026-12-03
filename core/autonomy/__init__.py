"""Phase 13 — Advanced Autonomous Agent.

Multi-agent coordination, specialist agents, reusable workflows, background
jobs, scheduled workflows, automatic error diagnosis, test-and-repair cycles,
a skill marketplace and optional plugin/remote surfaces.
"""

from __future__ import annotations

from .bus import MessageBus
from .coordinator import AgentCoordinator, AgentDispatcher
from .diagnostics import Diagnoser, RepairCycle
from .jobs import JobManager, JobStore
from .marketplace import SkillMarketplace
from .plugins import PluginLoader
from .remote import RemoteAccess
from .scheduler import ScheduleStore, WorkflowScheduler
from .schemas import (
    AgentMessage,
    AgentRole,
    CoordinationResult,
    Delegation,
    Diagnosis,
    JobRecord,
    JobStatus,
    MarketplaceEntry,
    PluginInfo,
    RemoteStatus,
    RepairReport,
    ScheduleEntry,
    SpecialistResult,
    WorkflowDefinition,
    WorkflowRun,
    WorkflowStep,
)
from .specialists import DEFAULT_SPECIALISTS, SpecialistRegistry, SpecialistSpec
from .studio import AutonomyStudio
from .workflows import WorkflowLibrary, WorkflowRunner

__all__ = [
    "AgentCoordinator",
    "AgentDispatcher",
    "AgentMessage",
    "AgentRole",
    "AutonomyStudio",
    "CoordinationResult",
    "DEFAULT_SPECIALISTS",
    "Delegation",
    "Diagnoser",
    "Diagnosis",
    "JobManager",
    "JobRecord",
    "JobStatus",
    "JobStore",
    "MarketplaceEntry",
    "MessageBus",
    "PluginInfo",
    "PluginLoader",
    "RemoteAccess",
    "RemoteStatus",
    "RepairCycle",
    "RepairReport",
    "ScheduleEntry",
    "ScheduleStore",
    "SpecialistRegistry",
    "SpecialistResult",
    "SpecialistSpec",
    "SkillMarketplace",
    "WorkflowDefinition",
    "WorkflowLibrary",
    "WorkflowRun",
    "WorkflowRunner",
    "WorkflowScheduler",
    "WorkflowStep",
]
