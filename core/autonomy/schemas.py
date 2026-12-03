"""Schemas for the Phase 13 autonomous-agent layer."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AgentRole(str, Enum):
    """The specialization a specialist agent performs."""

    GENERAL = "general"
    RESEARCH = "research"
    CODING = "coding"
    MEDIA = "media"
    QUALITY = "quality"


class Delegation(BaseModel):
    """A single unit of work handed to a specialist agent."""

    role: AgentRole
    instruction: str
    depends_on: list[str] = Field(default_factory=list)


class SpecialistResult(BaseModel):
    """The outcome of one specialist delegation."""

    role: AgentRole
    instruction: str
    status: str = "completed"
    output: str = ""
    tool_calls: int = 0
    issues: list[str] = Field(default_factory=list)
    error: str | None = None
    duration_ms: float = 0.0


class CoordinationResult(BaseModel):
    """The aggregated outcome of a multi-agent coordination run."""

    goal: str
    status: str = "completed"
    output: str = ""
    results: list[SpecialistResult] = Field(default_factory=list)
    completed: bool = False
    issues: list[str] = Field(default_factory=list)
    quality_summary: str = ""
    duration_ms: float = 0.0


class AgentMessage(BaseModel):
    """A message published on the agent-to-agent bus."""

    sender: str
    topic: str
    content: str
    data: dict = Field(default_factory=dict)
    timestamp: str = Field(default_factory=_now)


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class JobRecord(BaseModel):
    """A tracked long-running task / background job."""

    id: str
    kind: str  # workflow | coordination | task
    label: str = ""
    status: JobStatus = JobStatus.QUEUED
    created_at: str = Field(default_factory=_now)
    started_at: str | None = None
    finished_at: str | None = None
    progress: list[str] = Field(default_factory=list)
    result: dict | None = None
    error: str | None = None
    schedule_id: str | None = None


class WorkflowStep(BaseModel):
    id: str
    role: AgentRole
    instruction: str
    depends_on: list[str] = Field(default_factory=list)


class WorkflowDefinition(BaseModel):
    """A reusable, ordered task pipeline."""

    id: str
    name: str
    description: str = ""
    steps: list[WorkflowStep] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


class WorkflowRun(BaseModel):
    workflow_id: str
    status: str = "completed"
    steps: list[SpecialistResult] = Field(default_factory=list)
    output: str = ""
    completed: bool = False
    issues: list[str] = Field(default_factory=list)


class ScheduleEntry(BaseModel):
    """A recurring workflow trigger."""

    id: str
    workflow_id: str
    interval_seconds: float
    label: str = ""
    enabled: bool = True
    next_run_at: str | None = None
    last_run_at: str | None = None
    runs: int = 0


class Diagnosis(BaseModel):
    """An automatic diagnosis of an error or failure."""

    category: str
    summary: str
    likely_cause: str = ""
    suggested_fix: str = ""
    confidence: float = 0.5
    evidence: list[str] = Field(default_factory=list)


class RepairAttempt(BaseModel):
    attempt: int
    ok: bool
    diagnosis: Diagnosis | None = None
    detail: str = ""


class RepairReport(BaseModel):
    attempts: list[RepairAttempt] = Field(default_factory=list)
    resolved: bool = False
    summary: str = ""


class PluginInfo(BaseModel):
    name: str
    version: str = ""
    description: str = ""
    path: str = ""
    loaded: bool = False
    error: str | None = None


class MarketplaceEntry(BaseModel):
    id: str
    name: str
    description: str = ""
    version: str = ""
    source: str = ""
    installed: bool = False
    tags: list[str] = Field(default_factory=list)


class RemoteStatus(BaseModel):
    enabled: bool = False
    host: str = "127.0.0.1"
    port: int = 0
    token_required: bool = False
    note: str = ""
