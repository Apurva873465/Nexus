"""Safety rules for browser/desktop automation (Phase 8).

Two responsibilities:

* **Risk classification** — decide whether a specific action can act on the
  user's behalf (navigate, click, type, submit a form, run a program, ...). The
  permission layer then holds those calls for approval.
* **Redaction** — make sure credentials never leave the machine: passwords,
  tokens, card numbers and similar values are masked before an action is logged
  or shown to the model.

Nexus also refuses, outright, to defeat anti-bot/security controls. The blocked
actions live in :data:`~core.automation.actions.FORBIDDEN_ACTIONS`.
"""

from __future__ import annotations

from typing import Any, Iterator

from .actions import (
    BROWSER_SENSITIVE_LABELS,
    DESKTOP_SENSITIVE_LABELS,
    FORBIDDEN_ACTIONS,
)
from .errors import AutomationBlockedError
from .schemas import ActionRisk

# Phrases that suggest a money- or account-affecting request.
_INTENT_KEYWORDS: tuple[str, ...] = (
    "purchase",
    "buy",
    "checkout",
    "pay",
    "payment",
    "transfer",
    "wire",
    "invoice",
    "billing",
    "credit card",
    "card number",
    "cvv",
    "subscribe",
    "donate",
    "order",
    "send message",
    "send email",
    "publish",
    "delete account",
    "sign up",
    "register",
    "log in",
    "login",
    "sign in",
)

# Keys whose values are secrets and must never be logged or shown to the model.
_SECRET_HINTS: tuple[str, ...] = (
    "password",
    "passwd",
    "secret",
    "token",
    "auth",
    "credential",
    "otp",
    "cvv",
    "card",
    "pin",
    "ssn",
    "api_key",
    "apikey",
)

# URL fragments that mean a payment or authentication flow.
_URL_SENSITIVE: tuple[str, ...] = (
    "checkout",
    "payment",
    "bank",
    "wallet",
    "invoice",
    "billing",
    "login",
    "signin",
    "sign-in",
    "auth",
    "broker",
    "stripe",
    "paypal",
)


def is_forbidden(action: str) -> bool:
    """True when *action* is permanently refused."""
    return action in FORBIDDEN_ACTIONS


def ensure_action_allowed(action: str) -> None:
    """Raise :class:`AutomationBlockedError` for a permanently-refused action."""
    if action in FORBIDDEN_ACTIONS:
        raise AutomationBlockedError(
            f"The action '{action}' is permanently blocked: Nexus never bypasses "
            "CAPTCHAs or authentication controls and never handles credentials."
        )


def sensitive_url(url: str) -> str | None:
    """Return the sensitive fragment found in *url*, or ``None``."""
    lowered = str(url).lower()
    for hint in _URL_SENSITIVE:
        if hint in lowered:
            return hint
    return None


def detect_sensitive_intent(params: dict | None) -> str | None:
    """Return a matching sensitive phrase from the action's string values."""
    text = " ".join(_iter_strings(params)).lower()
    if not text:
        return None
    for keyword in _INTENT_KEYWORDS:
        if keyword in text:
            return keyword
    return None


def classify_browser(action: str, params: dict | None = None) -> ActionRisk:
    """Assess the risk of a browser action."""
    params = params or {}
    if action in FORBIDDEN_ACTIONS:
        return ActionRisk.at_risk(
            f"'{action}' is permanently blocked for safety.", "blocked action"
        )
    if action == "navigate":
        hint = sensitive_url(params.get("url", ""))
        if hint:
            return ActionRisk.at_risk(
                f"Navigating to a page that looks like a '{hint}' flow can involve "
                "payments or credentials.",
                "payment/auth flow",
            )
    intent = detect_sensitive_intent(params)
    if intent:
        return ActionRisk.at_risk(
            f"This request looks like it could '{intent}'.", intent
        )
    label = BROWSER_SENSITIVE_LABELS.get(action)
    if label:
        return ActionRisk.at_risk(
            f"'{action}' performs {label}, which acts on your behalf online.", label
        )
    return ActionRisk.safe()


def classify_desktop(action: str, params: dict | None = None) -> ActionRisk:
    """Assess the risk of a desktop action."""
    params = params or {}
    if action in FORBIDDEN_ACTIONS:
        return ActionRisk.at_risk(
            f"'{action}' is permanently blocked for safety.", "blocked action"
        )
    if action == "windows" and params.get("op", "list") == "list":
        return ActionRisk.safe()
    intent = detect_sensitive_intent(params)
    if intent:
        return ActionRisk.at_risk(
            f"This request looks like it could '{intent}'.", intent
        )
    label = DESKTOP_SENSITIVE_LABELS.get(action)
    if label:
        return ActionRisk.at_risk(
            f"'{action}' performs {label}, which acts directly on your machine.", label
        )
    return ActionRisk.safe()


def redact_params(params: dict | None) -> dict:
    """Return a copy of *params* with obvious secret values masked.

    Recurses through nested objects and lists (e.g. the ``fields`` map of a
    form fill) so a nested ``password``/``token`` value is masked too.
    """
    if not params:
        return {}
    redacted: dict = {}
    for key, value in params.items():
        if _looks_secret(key):
            redacted[key] = "***redacted***"
        elif isinstance(value, dict):
            redacted[key] = redact_params(value)
        elif isinstance(value, (list, tuple)):
            redacted[key] = [
                redact_params(item) if isinstance(item, dict) else item
                for item in value
            ]
        else:
            redacted[key] = value
    return redacted


def _looks_secret(key: str) -> bool:
    lowered = str(key).lower()
    return any(hint in lowered for hint in _SECRET_HINTS)


def _iter_strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _iter_strings(item)
    elif isinstance(value, (list, tuple, set)):
        for item in value:
            yield from _iter_strings(item)
