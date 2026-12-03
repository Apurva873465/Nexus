"""High-level browser automation facade (Phase 8).

Wraps the long-lived Playwright worker with Nexus' safety rules and the shared
automation log. Tools call :meth:`BrowserAutomation.perform`; the raw worker is
never touched directly.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from .facade import AutomationFacade
from .log import AutomationLog
from .safety import classify_browser

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ..execution.workers import PersistentWorker


class BrowserAutomation(AutomationFacade):
    """Typed, safety-aware wrapper around the browser worker."""

    kind = "browser"
    label = "Browser"

    def __init__(
        self,
        worker: "PersistentWorker | None",
        *,
        log: AutomationLog,
        logger: logging.Logger | None = None,
    ) -> None:
        super().__init__(worker, log=log, classifier=classify_browser, logger=logger)
