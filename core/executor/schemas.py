"""Schemas for multi-step execution."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from pydantic import BaseModel, Field


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"


class CapturedToolCall(BaseModel):
    """A single tool invocation captured during execution."""

    id: str
    name: str
    arguments: dict = Field(default_factory=dict)
    ok: bool = False
    output: str = ""
    error: str | None = None
    latency_ms: float | None = None
    denied: bool = False


class StepResult(BaseModel):
    """The outcome of executing one plan step."""

    step_id: str
    description: str
    status: StepStatus = StepStatus.PENDING
    output: str = ""
    tool_calls: list[CapturedToolCall] = Field(default_factory=list)
    iterations: int = 0
    error: str | None = None
    duration_ms: float = 0.0


class ExecutionOutcome(BaseModel):
    """The outcome of executing an entire plan."""

    status: StepStatus
    steps: list[StepResult] = Field(default_factory=list)
    final_output: str = ""
    tool_calls: int = 0
    iterations: int = 0
    duration_ms: float = 0.0


@dataclass
class ExecutionLimits:
    """Bounds that keep a run predictable and safe."""

    max_steps: int = 8
    max_iterations_per_step: int = 6
    max_tool_calls: int = 20
    max_tool_retries: int = 1
    max_model_retries: int = 1
    timeout_seconds: float = 300.0


@dataclass
class ExecutorEvent:
    """Neutral progress event emitted by the executor."""

    type: str
    message: str = ""
    data: dict = field(default_factory=dict)
