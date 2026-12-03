"""Errors raised by the browser/desktop automation subsystem (Phase 8)."""

from __future__ import annotations


class AutomationError(Exception):
    """Base class for every automation failure."""


class AutomationUnavailableError(AutomationError):
    """Automation is disabled, or its worker process is not running."""


class AutomationBlockedError(AutomationError):
    """An action was refused for safety reasons.

    Nexus never bypasses CAPTCHAs or authentication controls and never touches
    credentials, so such requests are blocked rather than attempted.
    """


class AutomationActionError(AutomationError):
    """An automation action was accepted but failed to complete."""


class AutomationTargetError(AutomationError):
    """An action's target (path, application, window) is invalid."""
