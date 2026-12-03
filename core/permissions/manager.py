"""Permission management (Phase 5).

Bundles the active :class:`PermissionPolicy`, the :class:`ApprovalBroker` and
the runtime-tunable settings (mode, threshold, allow/deny lists) behind one
object the agent and the API share.
"""

from __future__ import annotations

from enum import Enum

from .approvals import ApprovalBroker
from .base import PermissionLevel
from .policy import (
    AllowAllPolicy,
    DenyAllPolicy,
    GuardedPolicy,
    PermissionPolicy,
    ReadOnlyPolicy,
)


class PermissionMode(str, Enum):
    """How Nexus decides whether a tool call may run."""

    GUARD = "guard"          # auto-approve; ask only for genuinely risky calls
    AUTO = "auto"            # approve everything (trusted workflows)
    READ_ONLY = "read_only"  # deny anything with side effects
    ASK = "ask"              # ask for everything above the threshold
    DENY = "deny"            # deny everything


def _as_level(value: PermissionLevel | str | int) -> PermissionLevel:
    if isinstance(value, PermissionLevel):
        return value
    if isinstance(value, int):
        return PermissionLevel(value)
    return PermissionLevel[value.strip().upper()]


class PermissionManager:
    """Owns the active policy and approval broker."""

    def __init__(
        self,
        *,
        mode: PermissionMode | str = PermissionMode.GUARD,
        auto_approve_max: PermissionLevel | str = PermissionLevel.MODERATE,
        denied_tools: list[str] | None = None,
        allowed_tools: list[str] | None = None,
        approvals: ApprovalBroker | None = None,
    ) -> None:
        self._mode = PermissionMode(mode)
        self._auto_approve_max = _as_level(auto_approve_max)
        self._denied_tools = list(denied_tools or [])
        self._allowed_tools = list(allowed_tools) if allowed_tools else None
        self.approvals = approvals or ApprovalBroker()
        self._policy: PermissionPolicy = self._build()

    # -- policy construction ---------------------------------------------
    def _build(self) -> PermissionPolicy:
        if self._mode is PermissionMode.GUARD:
            return GuardedPolicy(
                denied_tools=set(self._denied_tools),
                allowed_tools=set(self._allowed_tools) if self._allowed_tools else None,
            )
        if self._mode is PermissionMode.AUTO:
            return AllowAllPolicy()
        if self._mode is PermissionMode.READ_ONLY:
            return ReadOnlyPolicy()
        if self._mode is PermissionMode.DENY:
            return DenyAllPolicy()
        # ASK: threshold policy (auto-approve <= threshold, ask above it).
        from .policy import DefaultPolicy

        return DefaultPolicy(
            auto_approve_max=self._auto_approve_max,
            denied_tools=set(self._denied_tools),
            allowed_tools=set(self._allowed_tools) if self._allowed_tools else None,
        )

    # -- accessors --------------------------------------------------------
    @property
    def policy(self) -> PermissionPolicy:
        return self._policy

    @property
    def mode(self) -> PermissionMode:
        return self._mode

    @property
    def auto_approve_max(self) -> PermissionLevel:
        return self._auto_approve_max

    @property
    def denied_tools(self) -> list[str]:
        return list(self._denied_tools)

    @property
    def allowed_tools(self) -> list[str] | None:
        return list(self._allowed_tools) if self._allowed_tools else None

    # -- mutation ---------------------------------------------------------
    def set_mode(self, mode: PermissionMode | str) -> PermissionMode:
        self._mode = PermissionMode(mode)
        self._policy = self._build()
        return self._mode

    def set_auto_approve_max(self, level: PermissionLevel | str) -> PermissionLevel:
        self._auto_approve_max = _as_level(level)
        if self._mode is PermissionMode.ASK:
            self._policy = self._build()
        return self._auto_approve_max

    def set_denied_tools(self, names: list[str]) -> list[str]:
        self._denied_tools = list(names)
        self._policy = self._build()
        return self._denied_tools

    def set_allowed_tools(self, names: list[str] | None) -> list[str] | None:
        self._allowed_tools = list(names) if names else None
        self._policy = self._build()
        return self.allowed_tools

    def describe(self) -> dict:
        return {
            "mode": self._mode.value,
            "auto_approve_max": self._auto_approve_max.name,
            "denied_tools": list(self._denied_tools),
            "allowed_tools": self.allowed_tools,
            "approval_timeout": self.approvals.timeout,
            "policy": self._policy.describe(),
        }


class PolicyPermissions:
    """Adapts a bare :class:`PermissionPolicy` to the manager's interface.

    Used by the executor when it is given a raw policy (no full
    :class:`PermissionManager`). Approvals are not wired to a client, so the
    runner is created in non-interactive mode alongside this adapter.
    """

    def __init__(self, policy: PermissionPolicy, approvals: ApprovalBroker | None = None) -> None:
        self.policy = policy
        self.approvals = approvals or ApprovalBroker(timeout=0.0)

    def describe(self) -> dict:
        return self.policy.describe()
