"""Risk assessment for tool calls (Phase 5).

Not every dangerous-looking action is *risky to the user*. Writing a file
inside the workspace is contained; deleting files, running arbitrary shell
commands, or controlling the desktop can genuinely harm the user. Tools
declare which of their calls are risky via :meth:`Tool.assess_risk`, and the
:class:`~core.permissions.policy.GuardedPolicy` holds only risky calls for
approval.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RiskAssessment:
    """Whether a specific tool invocation can put the user at risk."""

    risky: bool = False
    reason: str = ""

    @classmethod
    def safe(cls) -> "RiskAssessment":
        return cls(False, "")

    @classmethod
    def at_risk(cls, reason: str) -> "RiskAssessment":
        return cls(True, reason)
