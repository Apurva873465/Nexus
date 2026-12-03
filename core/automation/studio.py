"""The automation studio bundle (Phase 8).

Bundles the long-lived automation objects — the browser and desktop facades
plus the shared action log — mirroring the Phase 6 media and Phase 7 image
studios. The backend creates one per process and hands it to the automation
tools through ``context.metadata['runtime'].automation``.

The underlying worker processes are owned by the tool runtime; this bundle is a
thin, safety-aware layer over them.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from .actions import BROWSER_ACTIONS, DESKTOP_ACTIONS, FORBIDDEN_ACTIONS
from .browser import BrowserAutomation
from .desktop import DesktopAutomation
from .log import AutomationLog

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ..execution.workers import PersistentWorker

logger = logging.getLogger("nexus.automation")


@dataclass
class AutomationStudio:
    """Shared automation services for a single process."""

    workspace_root: Path
    log: AutomationLog
    browser: BrowserAutomation | None = None
    desktop: DesktopAutomation | None = None
    enabled: bool = True
    headless: bool = True

    @classmethod
    def create(
        cls,
        workspace_root: Path | str,
        *,
        browser_worker: "PersistentWorker | None" = None,
        desktop_worker: "PersistentWorker | None" = None,
        enabled: bool = True,
        headless: bool = True,
        max_history: int = 200,
        logger: logging.Logger | None = None,
    ) -> "AutomationStudio":
        log = logger or logging.getLogger("nexus.automation")
        automation_log = AutomationLog(max_history)
        browser = (
            BrowserAutomation(browser_worker, log=automation_log, logger=log.getChild("browser"))
            if enabled
            else None
        )
        desktop = (
            DesktopAutomation(desktop_worker, log=automation_log, logger=log.getChild("desktop"))
            if enabled
            else None
        )
        return cls(
            workspace_root=Path(workspace_root),
            log=automation_log,
            browser=browser,
            desktop=desktop,
            enabled=enabled,
            headless=headless,
        )

    def history(self, limit: int | None = None) -> list[dict]:
        """Recent automation actions (redacted), newest last."""
        return [record.as_dict() for record in self.log.recent(limit)]

    def status(self) -> dict:
        """Diagnostics for health checks and the automation API."""
        return {
            "enabled": self.enabled,
            "headless": self.headless,
            "workspace_root": str(self.workspace_root),
            "browser": {
                "available": bool(self.browser and self.browser.available),
                "actions": list(BROWSER_ACTIONS),
            },
            "desktop": {
                "available": bool(self.desktop and self.desktop.available),
                "actions": list(DESKTOP_ACTIONS),
            },
            "forbidden_actions": sorted(FORBIDDEN_ACTIONS),
            "log": self.log.summary(),
        }

    async def close(self) -> None:
        """Nothing to release: the workers are owned by the tool runtime."""
        return None
