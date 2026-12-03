"""The memory studio bundle (Phase 10).

Bundles the memory subsystem's long-lived objects — the SQLite store and the
engine — mirroring the Phase 6/7/9 studios. The backend creates one per process
and hands it to memory tools through ``context.metadata['runtime'].memory``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path

from .engine import MemoryEngine
from .store import SqliteStore

logger = logging.getLogger("nexus.memory")


@dataclass
class MemoryStudio:
    """The memory subsystem's shared services."""

    workspace_root: Path
    db_path: Path
    engine: MemoryEngine
    store: SqliteStore = field(repr=False)

    @classmethod
    def create(
        cls,
        workspace_root: Path | str,
        *,
        db_path: Path | str | None = None,
        max_context: int = 8,
        default_method: str = "keyword",
        logger: logging.Logger | None = None,
    ) -> "MemoryStudio":
        log = logger or logging.getLogger("nexus.memory")
        root = Path(workspace_root)
        target = Path(db_path) if db_path is not None else root / "database" / "memory.sqlite3"
        store = SqliteStore(target)
        engine = MemoryEngine(store, max_context=max_context, default_method=default_method)
        log.debug("Memory studio created at %s", target)
        return cls(workspace_root=root, db_path=target, engine=engine, store=store)

    @property
    def available(self) -> bool:
        return self.engine.available

    def status(self) -> dict[str, object]:
        """Diagnostics for health checks and the memory API."""
        return {
            "available": self.available,
            "db_path": str(self.db_path),
            "engine": self.engine.status(),
        }

    async def close(self) -> None:
        """Release the store's database engine."""
        self.store.close()
