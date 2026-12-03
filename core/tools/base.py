"""Tool abstraction.

A *tool* is a single, named capability the agent can invoke. Each tool
declares a JSON-schema for its arguments and a :class:`PermissionLevel`, and
implements :meth:`Tool.run`. Tools are assumed to be side-effect-aware: the
executor asks the permission policy before running anything.
"""

from __future__ import annotations

import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..permissions.base import PermissionLevel
from ..permissions.risk import RiskAssessment


@dataclass
class ToolContext:
    """Execution context handed to every tool."""

    workspace_root: Path
    run_id: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class ToolResult:
    """The outcome of a tool run."""

    ok: bool
    output: str = ""
    data: Any = None
    error: str | None = None
    latency_ms: float | None = None

    @classmethod
    def success(cls, output: str, *, data: Any = None, latency_ms: float | None = None) -> "ToolResult":
        return cls(ok=True, output=output, data=data, latency_ms=latency_ms)

    @classmethod
    def failure(cls, error: str, *, latency_ms: float | None = None) -> "ToolResult":
        return cls(ok=False, output="", error=error, latency_ms=latency_ms)

    def as_observation(self) -> str:
        """Text form returned to the model as a tool result."""
        if self.ok:
            return self.output
        return f"ERROR: {self.error}"


@dataclass
class ToolSpec:
    """Static description of a tool."""

    name: str
    description: str
    parameters: dict[str, Any]
    permission_level: PermissionLevel = PermissionLevel.SAFE
    category: str = "general"

    def openai_schema(self) -> dict[str, Any]:
        """The ``tools`` entry for the OpenAI Chat Completions API."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class Tool(ABC):
    """Base class for every Nexus tool."""

    name: str = ""
    description: str = ""
    # JSON schema for the arguments object.
    parameters: dict[str, Any] = {"type": "object", "properties": {}}
    permission_level: PermissionLevel = PermissionLevel.SAFE
    category: str = "general"
    # Optional per-tool wall-clock budget (seconds). When set, the runner uses
    # it instead of the global ``RunnerLimits.tool_timeout`` so slow tools
    # (e.g. media renders) are not cut off by the default limit.
    run_timeout: float | None = None

    @abstractmethod
    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        """Execute the tool with validated *arguments*."""

    # -- helpers ----------------------------------------------------------
    def spec(self) -> ToolSpec:
        return ToolSpec(
            name=self.name,
            description=self.description,
            parameters=self.parameters,
            permission_level=self.permission_level,
            category=self.category,
        )

    def assess_risk(
        self, arguments: dict[str, Any], context: ToolContext
    ) -> RiskAssessment:
        """Decide whether this specific call can put the user at risk.

        The default treats HIGH/CRITICAL tools as risky. Tools override this
        when risk depends on the arguments (e.g. a read-only browse is safe but
        navigating to an arbitrary site is not).
        """
        if self.permission_level >= PermissionLevel.HIGH:
            return RiskAssessment.at_risk(
                f"'{self.name}' is a high-risk operation ({self.permission_level.name})."
            )
        return RiskAssessment.safe()

    def openai_schema(self) -> dict[str, Any]:
        return self.spec().openai_schema()

    async def timed_run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        """Run the tool and record wall-clock latency."""
        started = time.perf_counter()
        result = await self.run(arguments, context)
        result.latency_ms = round((time.perf_counter() - started) * 1000, 2)
        return result


def parse_arguments(raw: str | dict[str, Any] | None) -> dict[str, Any]:
    """Best-effort parse of tool-call arguments (already-validated dict or JSON)."""
    if raw is None or raw == "":
        return {}
    if isinstance(raw, dict):
        return raw
    try:
        parsed = json.loads(raw)
    except ValueError:
        return {"_raw": raw}
    return parsed if isinstance(parsed, dict) else {"_value": parsed}
