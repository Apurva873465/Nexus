"""Shared fixtures for the memory studio tests (Phase 10).

The memory store is a self-contained SQLite database, so these fixtures run
without the backend application — mirroring the media/image/document test suites.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from core.execution.runtime import ToolRuntime
from core.memory import MemoryEngine, MemoryStudio, SqliteStore
from core.tools.base import ToolContext


@pytest.fixture
def store(tmp_path: Path) -> SqliteStore:
    return SqliteStore(tmp_path / "database" / "memory.sqlite3")


@pytest.fixture
def engine(store: SqliteStore) -> MemoryEngine:
    return MemoryEngine(store, max_context=5)


@pytest.fixture
def studio(tmp_path: Path) -> MemoryStudio:
    return MemoryStudio.create(tmp_path)


@pytest.fixture
def memory_context(tmp_path: Path, studio: MemoryStudio) -> ToolContext:
    runtime = ToolRuntime(memory=studio)
    return ToolContext(
        workspace_root=tmp_path, run_id="memory-test", metadata={"runtime": runtime}
    )
