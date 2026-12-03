"""Schemas for the memory & project-intelligence system (Phase 10).

Every model is a plain Pydantic model so tools and routers can ``model_dump``
them directly. The memory system persists six categories of knowledge —
conversations, projects, user preferences, task history, skill usage and
technical configuration — plus free-form typed notes (``MemoryEntry``).
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class MemoryKind(str, Enum):
    """The category a stored memory entry belongs to."""

    CONVERSATION = "conversation"
    PROJECT = "project"
    PREFERENCE = "preference"
    TASK = "task"
    SKILL = "skill_usage"
    CONFIG = "config"
    NOTE = "note"


class Role(str, Enum):
    """The author of a conversation turn."""

    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


class ConversationTurn(BaseModel):
    """A single message in a stored conversation."""

    id: str = ""
    project: str = ""
    session_id: str = ""
    role: Role = Role.USER
    content: str = ""
    created_at: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProjectRecord(BaseModel):
    """Persistent metadata about a project Nexus works on."""

    name: str
    title: str = ""
    description: str = ""
    status: str = "active"
    root_path: str = ""
    tags: list[str] = Field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""


class PreferenceRecord(BaseModel):
    """A user-approved preference (a durable "how I like things" fact)."""

    key: str
    value: str = ""
    scope: str = "global"
    approved: bool = False
    source: str = ""
    updated_at: str = ""


class TaskRecord(BaseModel):
    """History for one task Nexus carried out."""

    id: str = ""
    project: str = ""
    title: str = ""
    description: str = ""
    status: str = "queued"
    detail: dict[str, Any] = Field(default_factory=dict)
    created_at: str = ""
    updated_at: str = ""


class SkillUsageRecord(BaseModel):
    """One recorded use of a skill."""

    id: str = ""
    skill: str = ""
    project: str = ""
    task_id: str = ""
    outcome: str = "success"
    notes: str = ""
    created_at: str = ""


class ConfigRecord(BaseModel):
    """A technical configuration value worth remembering across runs."""

    key: str
    value: str = ""
    scope: str = "global"
    updated_at: str = ""


class MemoryEntry(BaseModel):
    """A free-form piece of remembered context (project notes, facts, ...)."""

    id: str = ""
    project: str = ""
    kind: MemoryKind = MemoryKind.NOTE
    text: str = ""
    tags: list[str] = Field(default_factory=list)
    source: str = ""
    importance: float = 0.5
    created_at: str = ""
    updated_at: str = ""


class MemoryHit(BaseModel):
    """A memory entry paired with its relevance score for a query."""

    entry: MemoryEntry
    score: float


class MemoryQuery(BaseModel):
    """Parameters for a relevance search over the memory store."""

    text: str = ""
    project: str | None = None
    kind: MemoryKind | None = None
    limit: int = 8
    min_score: float = 0.0
    method: str = "keyword"  # "keyword" | "vector"


class ProjectContext(BaseModel):
    """The assembled context used to resume work on a project.

    This is the Phase 10 completion criterion in object form: a project's
    metadata, its most relevant memories, recent tasks, approved preferences,
    technical config and recent conversation, all in one bundle.
    """

    project: ProjectRecord | None = None
    query: str = ""
    memories: list[MemoryHit] = Field(default_factory=list)
    tasks: list[TaskRecord] = Field(default_factory=list)
    preferences: list[PreferenceRecord] = Field(default_factory=list)
    config: list[ConfigRecord] = Field(default_factory=list)
    conversation: list[ConversationTurn] = Field(default_factory=list)
    text: str = ""
