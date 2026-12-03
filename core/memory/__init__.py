"""Memory & project intelligence (Phase 10).

A persistent memory system that lets Nexus resume a project using previously
stored context. It records six categories of knowledge — conversations,
projects, user preferences, task history, skill usage and technical
configuration — plus free-form notes, all in a self-contained SQLite store, and
retrieves the most relevant memory for a query via offline keyword or vector
scoring.
"""

from __future__ import annotations

from .engine import MemoryEngine
from .errors import (
    MemoryError,
    MemoryNotFoundError,
    MemoryStoreError,
    MemoryValidationError,
)
from .retrieval import HashingEmbedder, cosine, keyword_score, select_relevant, tokenize
from .schemas import (
    ConfigRecord,
    ConversationTurn,
    MemoryEntry,
    MemoryHit,
    MemoryKind,
    MemoryQuery,
    PreferenceRecord,
    ProjectContext,
    ProjectRecord,
    Role,
    SkillUsageRecord,
    TaskRecord,
)
from .store import MemoryBase, MemoryStore, SqliteStore
from .studio import MemoryStudio

__all__ = [
    # studio / engine
    "MemoryStudio",
    "MemoryEngine",
    # store
    "MemoryStore",
    "SqliteStore",
    "MemoryBase",
    # schemas
    "MemoryKind",
    "Role",
    "ConversationTurn",
    "ProjectRecord",
    "PreferenceRecord",
    "TaskRecord",
    "SkillUsageRecord",
    "ConfigRecord",
    "MemoryEntry",
    "MemoryHit",
    "MemoryQuery",
    "ProjectContext",
    # errors
    "MemoryError",
    "MemoryNotFoundError",
    "MemoryValidationError",
    "MemoryStoreError",
    # retrieval
    "tokenize",
    "keyword_score",
    "select_relevant",
    "HashingEmbedder",
    "cosine",
]
