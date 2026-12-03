"""Schemas for task understanding, classification and planning."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class TaskComplexity(str, Enum):
    SIMPLE = "simple"        # one direct answer / one tool call
    COMPOUND = "compound"    # a few ordered steps
    COMPLEX = "complex"      # many steps, dependencies, or long-running work


class TaskType(str, Enum):
    QUESTION = "question"    # information / explanation
    ACTION = "action"        # perform an operation with tools
    CODE = "code"            # write / run / fix code
    RESEARCH = "research"    # gather and synthesise information
    MEDIA = "media"          # images / video / audio
    MIXED = "mixed"          # combination of the above
    CHAT = "chat"            # small talk, no tools needed
    OTHER = "other"


class TaskUnderstanding(BaseModel):
    """A structured restatement of what the user actually wants."""

    goal: str
    constraints: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    requires_tools: bool = True


class TaskClassification(BaseModel):
    task_type: TaskType = TaskType.OTHER
    complexity: TaskComplexity = TaskComplexity.SIMPLE
    risk: str = "low"  # low | medium | high
    needs_planning: bool = True
    rationale: str = ""


class PlanStep(BaseModel):
    """A single unit of work in a plan."""

    id: str
    description: str
    expected_output: str = ""
    suggested_tools: list[str] = Field(default_factory=list)
    depends_on: list[str] = Field(default_factory=list)


class Plan(BaseModel):
    goal: str
    steps: list[PlanStep] = Field(default_factory=list)
    notes: str = ""

    @property
    def is_empty(self) -> bool:
        return not self.steps

    def step(self, step_id: str) -> PlanStep | None:
        for s in self.steps:
            if s.id == step_id:
                return s
        return None

    def summary(self) -> str:
        lines = [f"Goal: {self.goal}"]
        for index, s in enumerate(self.steps, start=1):
            line = f"{index}. [{s.id}] {s.description}"
            if s.suggested_tools:
                line += f" (tools: {', '.join(s.suggested_tools)})"
            lines.append(line)
        if self.notes:
            lines.append(f"Notes: {self.notes}")
        return "\n".join(lines)
