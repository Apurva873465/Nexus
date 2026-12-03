"""The document studio bundle (Phase 9).

Bundles the document subsystem's long-lived objects — the engine and the
template catalog — mirroring the Phase 6 media studio and Phase 7 image studio.
The backend creates one per process and hands it to document tools through
``context.metadata['runtime'].documents``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from .engine import DocumentEngine
from .templates import list_templates

logger = logging.getLogger("nexus.documents")


@dataclass
class DocumentStudio:
    """The document subsystem's shared services."""

    workspace_root: Path
    outputs_dir: Path
    presentations_dir: Path
    engine: DocumentEngine

    @classmethod
    def create(
        cls,
        workspace_root: Path | str,
        *,
        logger: logging.Logger | None = None,
    ) -> "DocumentStudio":
        log = logger or logging.getLogger("nexus.documents")
        root = Path(workspace_root)
        documents = root / "outputs" / "documents"
        presentations = root / "outputs" / "presentations"
        documents.mkdir(parents=True, exist_ok=True)
        presentations.mkdir(parents=True, exist_ok=True)

        engine = DocumentEngine(outputs_dir=documents, templates=list_templates())
        log.debug("Document studio created at %s", documents)
        return cls(
            workspace_root=root,
            outputs_dir=documents,
            presentations_dir=presentations,
            engine=engine,
        )

    @property
    def available(self) -> bool:
        return self.engine.available

    def status(self) -> dict[str, object]:
        """Diagnostics for health checks and the documents API."""
        return {
            "available": self.available,
            "engine": self.engine.status(),
            "outputs": str(self.outputs_dir),
            "presentations": str(self.presentations_dir),
        }

    async def close(self) -> None:
        """Nothing to release: the document engine holds no external resources."""
        return None
