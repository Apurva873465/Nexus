"""Data structures for the automation subsystem (Phase 8)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AutomationKind(str, Enum):
    """Which automation surface an action belongs to."""

    BROWSER = "browser"
    DESKTOP = "desktop"


@dataclass
class ActionRisk:
    """Whether a specific automation action can put the user at risk."""

    risky: bool = False
    reason: str = ""
    sensitive: str | None = None

    @classmethod
    def safe(cls) -> "ActionRisk":
        return cls(False, "", None)

    @classmethod
    def at_risk(cls, reason: str, sensitive: str | None = None) -> "ActionRisk":
        return cls(True, reason, sensitive)


@dataclass
class ActionOutcome:
    """The result of one automation action."""

    ok: bool
    kind: str
    action: str
    summary: str = ""
    data: dict = field(default_factory=dict)
    error: str | None = None
    sensitive: str | None = None

    @classmethod
    def success(
        cls,
        kind: str,
        action: str,
        summary: str,
        *,
        data: dict | None = None,
        sensitive: str | None = None,
    ) -> "ActionOutcome":
        return cls(
            ok=True,
            kind=kind,
            action=action,
            summary=summary,
            data=dict(data or {}),
            sensitive=sensitive,
        )

    @classmethod
    def failure(
        cls,
        kind: str,
        action: str,
        error: str,
        *,
        sensitive: str | None = None,
    ) -> "ActionOutcome":
        return cls(ok=False, kind=kind, action=action, error=error, sensitive=sensitive)

    def as_observation(self) -> str:
        return self.summary if self.ok else f"ERROR: {self.error}"


@dataclass
class ActionRecord:
    """A redacted audit record of a single automation action."""

    id: str
    kind: str
    action: str
    params: dict
    ok: bool
    summary: str = ""
    error: str | None = None
    sensitive: str | None = None
    created_at: str = field(default_factory=_now)

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "action": self.action,
            "params": self.params,
            "ok": self.ok,
            "summary": self.summary,
            "error": self.error,
            "sensitive": self.sensitive,
            "created_at": self.created_at,
        }
