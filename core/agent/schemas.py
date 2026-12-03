"""Agent-level schemas: requests, events and results."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, Field

from ..executor.schemas import StepResult
from ..llm.schemas import ChatMessage
from ..planner.schemas import PlanStep
from ..skills.schemas import SkillMatch


class AgentStatus(str, Enum):
    COMPLETED = "completed"    # goal achieved and verified
    PARTIAL = "partial"        # ran, produced output, but verification flagged gaps
    FAILED = "failed"          # could not complete
    CANCELLED = "cancelled"    # cancelled by the user
    DENIED = "denied"          # blocked by the permission policy


class AgentRequest(BaseModel):
    """A request to run the agent on a single user message."""

    message: str
    history: list[ChatMessage] = Field(default_factory=list)
    provider: str | None = None
    model: str | None = None
    conversation_id: str | None = None
    max_steps: int | None = None
    run_id: str | None = None


class AgentEvent(BaseModel):
    """A single progress event streamed during a run."""

    type: str
    message: str = ""
    data: dict = Field(default_factory=dict)
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class AgentResult(BaseModel):
    """The full outcome of an agent run."""

    run_id: str
    status: AgentStatus
    output: str = ""
    goal: str = ""
    plan: list[PlanStep] = Field(default_factory=list)
    steps: list[StepResult] = Field(default_factory=list)
    tool_calls: int = 0
    iterations: int = 0
    duration_ms: float = 0.0
    completed: bool = False
    issues: list[str] = Field(default_factory=list)
    error: str | None = None
    skills: list[SkillMatch] = Field(default_factory=list)
    events: list[AgentEvent] = Field(default_factory=list)
