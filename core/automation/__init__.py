"""Browser and desktop automation (Phase 8).

Nexus can drive a real browser (Playwright/Chromium) and the desktop
(PyAutoGUI) through long-lived worker processes. This package adds the safety
layer on top:

* :mod:`core.automation.actions` — the canonical action vocabulary;
* :mod:`core.automation.safety` — risk classification + credential redaction;
* :class:`BrowserAutomation` / :class:`DesktopAutomation` — safety-aware facades;
* :class:`AutomationStudio` — the bundle the backend shares with the tools.

Nexus never bypasses CAPTCHAs or authentication controls and never handles
credentials; such requests are refused before they reach a worker.
"""

from __future__ import annotations

from .actions import (
    BROWSER_ACTIONS,
    DESKTOP_ACTIONS,
    FORBIDDEN_ACTIONS,
)
from .browser import BrowserAutomation
from .desktop import DesktopAutomation
from .errors import (
    AutomationActionError,
    AutomationBlockedError,
    AutomationError,
    AutomationTargetError,
    AutomationUnavailableError,
)
from .facade import AutomationFacade
from .log import AutomationLog
from .safety import (
    classify_browser,
    classify_desktop,
    detect_sensitive_intent,
    ensure_action_allowed,
    is_forbidden,
    redact_params,
    sensitive_url,
)
from .schemas import (
    ActionOutcome,
    ActionRecord,
    ActionRisk,
    AutomationKind,
)
from .studio import AutomationStudio

__all__ = [
    # actions
    "BROWSER_ACTIONS",
    "DESKTOP_ACTIONS",
    "FORBIDDEN_ACTIONS",
    # facades + studio
    "AutomationFacade",
    "BrowserAutomation",
    "DesktopAutomation",
    "AutomationStudio",
    "AutomationLog",
    # safety
    "classify_browser",
    "classify_desktop",
    "detect_sensitive_intent",
    "ensure_action_allowed",
    "is_forbidden",
    "redact_params",
    "sensitive_url",
    # schemas
    "ActionOutcome",
    "ActionRecord",
    "ActionRisk",
    "AutomationKind",
    # errors
    "AutomationError",
    "AutomationUnavailableError",
    "AutomationBlockedError",
    "AutomationActionError",
    "AutomationTargetError",
]
