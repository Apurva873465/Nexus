"""High-level desktop automation facade (Phase 8).

Wraps the long-lived PyAutoGUI worker with Nexus' safety rules and the shared
automation log. The user's mouse/keyboard are only touched when an action
explicitly asks for it, and PyAutoGUI's failsafe remains enabled in the worker.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from .facade import AutomationFacade
from .log import AutomationLog
from .safety import classify_desktop

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ..execution.workers import PersistentWorker


class DesktopAutomation(AutomationFacade):
    """Typed, safety-aware wrapper around the desktop worker."""

    kind = "desktop"
    label = "Desktop"

    def __init__(
        self,
        worker: "PersistentWorker | None",
        *,
        log: AutomationLog,
        logger: logging.Logger | None = None,
    ) -> None:
        super().__init__(worker, log=log, classifier=classify_desktop, logger=logger)
