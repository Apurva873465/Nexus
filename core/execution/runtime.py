"""The tool runtime bundle (Phase 5).

Bundles the execution engine, the process registry, the optional
browser/desktop worker processes and the Phase 6/7/9/10 studios (media, images,
documents, memory). The agent hands this to every
:class:`~core.tools.base.ToolContext` (via ``context.metadata['runtime']``) so
tools can reach the machinery without hard dependencies in their constructors
(which keeps tool enumeration cheap and side-effect-free).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .engine import ExecutionEngine
from .processes import ProcessRegistry
from .workers import PersistentWorker

if TYPE_CHECKING:  # pragma: no cover - typing only, avoids importing eagerly
    from ..automation.studio import AutomationStudio
    from ..media.studio import MediaStudio
    from ..images.studio import ImageStudio
    from ..documents.studio import DocumentStudio
    from ..memory.studio import MemoryStudio
    from ..autonomy.studio import AutonomyStudio


@dataclass
class ToolRuntime:
    """Runtime services available to tools during a run."""

    engine: ExecutionEngine | None = None
    processes: ProcessRegistry | None = None
    browser: PersistentWorker | None = None
    desktop: PersistentWorker | None = None
    media: "MediaStudio | None" = None
    images: "ImageStudio | None" = None
    automation: "AutomationStudio | None" = None
    documents: "DocumentStudio | None" = None
    memory: "MemoryStudio | None" = None
    autonomy: "AutonomyStudio | None" = None

    async def shutdown(self) -> None:
        """Stop workers and terminate any leftover processes."""
        if self.browser is not None:
            await self.browser.stop()
        if self.desktop is not None:
            await self.desktop.stop()
        if self.engine is not None:
            await self.engine.close()
        if self.media is not None:
            await self.media.close()
        if self.images is not None:
            await self.images.close()
        if self.automation is not None:
            await self.automation.close()
        if self.documents is not None:
            await self.documents.close()
        if self.memory is not None:
            await self.memory.close()
        if self.autonomy is not None:
            await self.autonomy.stop()
