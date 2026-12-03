"""Permission policies.

A policy maps a :class:`PermissionRequest` to a :class:`PermissionDecision`.
The :class:`DefaultPolicy` auto-approves anything at or below a configurable
level and holds higher-risk calls for approval; :class:`AllowAllPolicy` and
:class:`DenyAllPolicy` are used in tests and in locked-down contexts.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from .base import Decision, PermissionDecision, PermissionLevel, PermissionRequest


class PermissionPolicy(ABC):
    """Decides whether a tool call may run."""

    @abstractmethod
    async def evaluate(self, request: PermissionRequest) -> PermissionDecision:
        """Return the decision for *request*."""

    def describe(self) -> dict:
        """Small description used by the API/diagnostics."""
        return {"policy": type(self).__name__}


class DefaultPolicy(PermissionPolicy):
    """Threshold policy: allow up to *auto_approve_max*, hold the rest."""

    def __init__(
        self,
        *,
        auto_approve_max: PermissionLevel = PermissionLevel.MODERATE,
        denied_tools: set[str] | None = None,
        allowed_tools: set[str] | None = None,
    ) -> None:
        self.auto_approve_max = auto_approve_max
        self.denied_tools = set(denied_tools or ())
        self.allowed_tools = set(allowed_tools) if allowed_tools else None

    async def evaluate(self, request: PermissionRequest) -> PermissionDecision:
        if request.tool_name in self.denied_tools:
            return PermissionDecision(
                Decision.DENY, f"Tool '{request.tool_name}' is denied by policy."
            )
        if self.allowed_tools is not None and request.tool_name not in self.allowed_tools:
            return PermissionDecision(
                Decision.DENY, f"Tool '{request.tool_name}' is not in the allowed set."
            )
        if request.level <= self.auto_approve_max:
            return PermissionDecision(
                Decision.ALLOW,
                f"Auto-approved: {request.tool_name} is {request.level.name} "
                f"(<= {self.auto_approve_max.name}).",
            )
        return PermissionDecision(
            Decision.REQUIRE_APPROVAL,
            f"{request.tool_name} is {request.level.name} and requires approval "
            f"(auto-approve threshold: {self.auto_approve_max.name}).",
        )

    def describe(self) -> dict:
        return {
            "policy": type(self).__name__,
            "auto_approve_max": self.auto_approve_max.name,
            "denied_tools": sorted(self.denied_tools),
        }


class AllowAllPolicy(DefaultPolicy):
    """Auto-approves every level (used for trusted/testing runs)."""

    def __init__(self) -> None:
        super().__init__(auto_approve_max=PermissionLevel.CRITICAL)


class DenyAllPolicy(PermissionPolicy):
    """Denies every tool call (used to verify the denial path)."""

    async def evaluate(self, request: PermissionRequest) -> PermissionDecision:
        return PermissionDecision(
            Decision.DENY, f"All tool calls are denied; '{request.tool_name}' blocked."
        )


class GuardedPolicy(PermissionPolicy):
    """Auto-approve anything that cannot harm the user; hold risky calls.

    This is Nexus's default posture: Nexus acts freely on safe operations but
    stops and asks before anything that could put the user's system, data or
    security at risk (destructive file operations, shell/python execution,
    desktop control, external uploads, ...). A tool marks a specific call as
    risky through :meth:`Tool.assess_risk`.
    """

    def __init__(
        self,
        *,
        denied_tools: set[str] | None = None,
        allowed_tools: set[str] | None = None,
    ) -> None:
        self.denied_tools = set(denied_tools or ())
        self.allowed_tools = set(allowed_tools) if allowed_tools else None

    async def evaluate(self, request: PermissionRequest) -> PermissionDecision:
        if request.tool_name in self.denied_tools:
            return PermissionDecision(
                Decision.DENY, f"Tool '{request.tool_name}' is denied by policy."
            )
        if self.allowed_tools is not None and request.tool_name not in self.allowed_tools:
            return PermissionDecision(
                Decision.DENY, f"Tool '{request.tool_name}' is not in the allowed set."
            )
        if request.risky:
            reason = request.risk_reason or (
                f"'{request.tool_name}' can put you at risk."
            )
            return PermissionDecision(Decision.REQUIRE_APPROVAL, reason)
        return PermissionDecision(
            Decision.ALLOW,
            f"Auto-approved: '{request.tool_name}' is not flagged as risky.",
        )

    def describe(self) -> dict:
        return {
            "policy": type(self).__name__,
            "mode": "guard",
            "denied_tools": sorted(self.denied_tools),
            "allowed_tools": sorted(self.allowed_tools) if self.allowed_tools else None,
        }


class ReadOnlyPolicy(PermissionPolicy):
    """Allows read-only tools only; denies anything with side effects."""

    def __init__(self, *, max_level: PermissionLevel = PermissionLevel.LOW) -> None:
        self.max_level = max_level

    async def evaluate(self, request: PermissionRequest) -> PermissionDecision:
        if request.level <= self.max_level:
            return PermissionDecision(
                Decision.ALLOW,
                f"Read-only mode: '{request.tool_name}' is {request.level.name} "
                f"(<= {self.max_level.name}).",
            )
        return PermissionDecision(
            Decision.DENY,
            f"Read-only mode: '{request.tool_name}' is {request.level.name} and is "
            "blocked because it has side effects.",
        )

    def describe(self) -> dict:
        return {"policy": type(self).__name__, "mode": "read_only", "max_level": self.max_level.name}
