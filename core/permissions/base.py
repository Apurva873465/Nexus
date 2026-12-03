"""Permission primitives.

Nexus is approval-based: every tool declares a risk *level*, and a *policy*
decides whether a call is allowed automatically, denied, or held for explicit
user approval. Phase 3 establishes the interface and a working baseline
policy; Phase 5 builds the full permission system on top of it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum, IntEnum


class PermissionLevel(IntEnum):
    """Risk level attached to a tool (higher = more dangerous)."""

    SAFE = 0        # read-only, no side effects (calculate, read time)
    LOW = 1         # reads workspace data
    MODERATE = 2    # writes inside the workspace
    HIGH = 3        # shell, installs, network uploads, deletes
    CRITICAL = 4    # destructive / irreversible / outside the workspace

    def __str__(self) -> str:  # pragma: no cover - cosmetic
        return self.name.lower()


class Decision(str, Enum):
    """Outcome of evaluating a permission request."""

    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_APPROVAL = "require_approval"


@dataclass
class PermissionRequest:
    """A single tool call awaiting a permission decision."""

    tool_name: str
    level: PermissionLevel
    arguments: dict = field(default_factory=dict)
    run_id: str | None = None
    reason: str | None = None
    category: str = "general"
    # Risk assessment (Phase 5): a *risky* call can harm the user's system,
    # data or security, so it is held for approval even in permissive modes.
    risky: bool = False
    risk_reason: str = ""
    request_id: str | None = None


@dataclass
class PermissionDecision:
    """The policy's answer for a :class:`PermissionRequest`."""

    decision: Decision
    reason: str = ""

    @property
    def allowed(self) -> bool:
        return self.decision is Decision.ALLOW

    @property
    def needs_approval(self) -> bool:
        return self.decision is Decision.REQUIRE_APPROVAL

    @property
    def denied(self) -> bool:
        return self.decision is Decision.DENY
