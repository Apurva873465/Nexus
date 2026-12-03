"""The tool runner (Phase 5).

Executes a single tool call through the full controlled pipeline:

    1. validate arguments against the tool's JSON schema,
    2. assess risk and ask the permission policy,
    3. request explicit approval when required (and wait for it),
    4. run the tool in isolation with a time limit,
    5. validate/normalise the result,
    6. record an audit entry (arguments redacted).

Both the agent executor and the direct ``/api/tools`` endpoint go through this
one path, so permissions and auditing cannot be bypassed.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from ..permissions.approvals import ApprovalBroker, ApprovalStatus, redact_arguments
from ..permissions.base import PermissionRequest
from ..permissions.manager import PermissionManager
from ..permissions.risk import RiskAssessment
from ..runtime import CancellationToken
from .audit import AuditEntry, AuditLog
from .limits import RunnerLimits
from .runtime import ToolRuntime
from ..tools.base import ToolContext
from ..tools.errors import ToolError, ToolNotFoundError, ToolValidationError
from ..tools.registry import ToolRegistry
from ..tools.validation import validate_arguments, validate_result

RunnerEventSink = Callable[[str, str, dict], Awaitable[None] | None]


async def _emit(sink: RunnerEventSink | None, type_: str, message: str, data: dict) -> None:
    if sink is None:
        return
    result = sink(type_, message, data)
    if inspect.isawaitable(result):
        await result


@dataclass
class ToolCallOutcome:
    """The full result of running one tool call."""

    name: str
    arguments: dict = field(default_factory=dict)
    ok: bool = False
    output: str = ""
    error: str | None = None
    denied: bool = False
    approval: str | None = None
    latency_ms: float | None = None
    category: str = "general"
    level: str = "SAFE"

    def observation(self) -> str:
        """Text handed back to the model as a tool result."""
        if self.ok:
            return self.output
        if self.error:
            return f"ERROR: {self.error}"
        return f"ERROR: tool '{self.name}' did not run."


class ToolRunner:
    """Runs tool calls with validation, permissions, approvals and auditing."""

    def __init__(
        self,
        registry: ToolRegistry,
        *,
        permissions: PermissionManager,
        runtime: ToolRuntime | None = None,
        limits: RunnerLimits | None = None,
        audit: AuditLog | None = None,
        interactive: bool = True,
        logger: logging.Logger | None = None,
    ) -> None:
        self.registry = registry
        self.permissions = permissions
        self.runtime = runtime
        self.limits = limits or RunnerLimits()
        self.audit = audit
        # When False, an approval-worthy call is *not* run but is reported as
        # "require_approval" instead of blocking on a broker that has no client.
        self.interactive = interactive
        self.logger = logger or logging.getLogger("nexus.execution.runner")

    @property
    def approvals(self) -> ApprovalBroker:
        return self.permissions.approvals

    def with_registry(self, registry: ToolRegistry) -> "ToolRunner":
        """A runner bound to the same services but a (scoped) tool registry."""
        return ToolRunner(
            registry,
            permissions=self.permissions,
            runtime=self.runtime,
            limits=self.limits,
            audit=self.audit,
            interactive=self.interactive,
            logger=self.logger,
        )

    # -- pipeline ---------------------------------------------------------
    async def run_call(
        self,
        name: str,
        arguments: dict | None,
        *,
        context: ToolContext,
        token: CancellationToken | None = None,
        on_event: RunnerEventSink | None = None,
    ) -> ToolCallOutcome:
        raw_arguments = dict(arguments or {})

        try:
            tool = self.registry.get(name)
        except ToolNotFoundError:
            return self._audit(
                ToolCallOutcome(
                    name=name,
                    arguments=raw_arguments,
                    ok=False,
                    error=f"Unknown tool '{name}'. "
                    f"Available: {', '.join(self.registry.names()) or 'none'}.",
                ),
                context,
            )

        # 1. input validation
        try:
            arguments = validate_arguments(tool.parameters, raw_arguments, tool=name)
        except ToolValidationError as exc:
            return self._audit(
                ToolCallOutcome(
                    name=name,
                    arguments=raw_arguments,
                    ok=False,
                    error=f"invalid arguments for '{name}': {exc.message}",
                    category=tool.category,
                    level=tool.permission_level.name,
                ),
                context,
            )

        base = ToolCallOutcome(
            name=name,
            arguments=arguments,
            category=tool.category,
            level=tool.permission_level.name,
        )

        # 2. risk + permission
        risk: RiskAssessment = tool.assess_risk(arguments, context)
        decision = await self.permissions.policy.evaluate(
            PermissionRequest(
                tool_name=name,
                level=tool.permission_level,
                arguments=arguments,
                run_id=context.run_id,
                category=tool.category,
                risky=risk.risky,
                risk_reason=risk.reason,
            )
        )
        if decision.denied:
            base.denied = True
            base.approval = "denied"
            base.error = (
                f"tool '{name}' was not run ({decision.decision.value}): "
                f"{decision.reason}"
            )
            await _emit(on_event, "tool_denied", decision.reason, {"tool": name})
            return self._audit(base, context)

        # 3. approval (only when the policy asks for it)
        if decision.needs_approval:
            if not self.interactive:
                # No approval client is attached (e.g. a bare policy in tests):
                # report the requirement without blocking on a broker.
                base.denied = False
                base.approval = "require_approval"
                base.error = (
                    f"tool '{name}' was not run (require_approval): {decision.reason}"
                )
                return self._audit(base, context)
            approval = await self.approvals.request(
                tool_name=name,
                level=tool.permission_level.name,
                reason=risk.reason or decision.reason,
                category=tool.category,
                arguments=arguments,
                run_id=context.run_id,
                on_event=lambda record: _emit(
                    on_event,
                    "approval_request",
                    record.reason,
                    {
                        **record.summary(),
                        "arguments": redact_arguments(record.arguments),
                    },
                ),
            )
            await _emit(
                on_event,
                "approval_resolved",
                approval.status.value,
                {
                    "tool": name,
                    "status": approval.status.value,
                    "decided_by": approval.decided_by,
                },
            )
            base.approval = approval.status.value
            if not approval.approved:
                base.denied = True
                base.error = (
                    f"tool '{name}' was not run (denied): "
                    f"{approval.reason or 'approval was not granted'}"
                )
                return self._audit(base, context)
        else:
            base.approval = "auto"

        # 4/5. run with a bounded retry loop and output validation
        outcome = await self._run_tool(tool, arguments, context, token, base)
        return self._audit(outcome, context)

    async def _run_tool(
        self,
        tool,
        arguments: dict,
        context: ToolContext,
        token: CancellationToken | None,
        base: ToolCallOutcome,
    ) -> ToolCallOutcome:
        attempts = max(1, self.limits.tool_retries + 1)
        limit = getattr(tool, "run_timeout", None) or self.limits.tool_timeout
        for attempt in range(attempts):
            if token is not None:
                token.raise_if_cancelled()
            try:
                result = await asyncio.wait_for(
                    tool.timed_run(arguments, context),
                    timeout=limit,
                )
            except (asyncio.TimeoutError, TimeoutError):
                base.ok = False
                base.error = (
                    f"Tool '{tool.name}' exceeded the {limit:g}s "
                    "time limit and was stopped."
                )
                return base
            except ToolValidationError as exc:
                base.ok = False
                base.error = f"invalid arguments for '{tool.name}': {exc.message}"
                return base
            except ToolError as exc:
                if exc.retryable and attempt < attempts - 1:
                    self.logger.warning("tool '%s' retryable failure: %s", tool.name, exc.message)
                    await asyncio.sleep(min(1.0, 0.25 * (2**attempt)))
                    continue
                base.ok = False
                base.error = f"Tool '{tool.name}' failed: {exc.message}"
                return base
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - a tool bug must not kill the run
                self.logger.exception("Tool '%s' raised unexpectedly", tool.name)
                base.ok = False
                base.error = f"Tool '{tool.name}' crashed: {exc}"
                return base

            result = validate_result(
                result, tool=tool.name, max_output_bytes=self.limits.max_output_bytes
            )
            base.ok = result.ok
            base.output = result.output
            base.error = result.error
            base.latency_ms = result.latency_ms
            return base

        base.ok = False
        base.error = f"Tool '{tool.name}' failed after {attempts} attempts."
        return base

    # -- audit ------------------------------------------------------------
    def _audit(self, outcome: ToolCallOutcome, context: ToolContext) -> ToolCallOutcome:
        if self.audit is not None:
            self.audit.record(
                AuditEntry(
                    tool=outcome.name,
                    ok=outcome.ok,
                    category=outcome.category,
                    level=outcome.level,
                    run_id=context.run_id,
                    arguments=outcome.arguments,
                    denied=outcome.denied,
                    approval=outcome.approval,
                    duration_ms=outcome.latency_ms,
                    error=outcome.error,
                )
            )
        return outcome
