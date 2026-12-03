"""Phase 5 tests: the ToolRunner pipeline (validation, permissions, approvals,
execution limits, auditing and cancellation)."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from core.execution.audit import AuditLog
from core.execution.limits import RunnerLimits
from core.execution.runner import ToolRunner
from core.permissions.approvals import ApprovalBroker, ApprovalStatus
from core.permissions.base import PermissionLevel
from core.permissions.manager import PermissionManager
from core.permissions.risk import RiskAssessment
from core.runtime import AgentCancelled, CancellationToken
from core.tools.base import Tool, ToolContext, ToolResult
from core.tools.errors import ToolError, ToolExecutionError
from core.tools.registry import ToolRegistry


def run(coro):
    return asyncio.run(coro)


class SafeTool(Tool):
    name = "safe"
    description = "A safe echo tool."
    parameters = {
        "type": "object",
        "properties": {"value": {"type": "string"}},
        "required": ["value"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.SAFE
    category = "test"

    async def run(self, arguments, context):
        return ToolResult.success(f"ok:{arguments['value']}")


class RiskyTool(Tool):
    name = "risky"
    description = "A tool that can harm the user."
    parameters = {
        "type": "object",
        "properties": {"password": {"type": "string"}},
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.HIGH
    category = "test"

    async def run(self, arguments, context):
        return ToolResult.success("risky-done")

    def assess_risk(self, arguments, context):
        return RiskAssessment.at_risk("this can harm you")


class SlowTool(Tool):
    name = "slow"
    description = "Sleeps for a while."
    parameters = {"type": "object", "properties": {}}
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments, context):
        await asyncio.sleep(1.0)
        return ToolResult.success("late")


class CrashTool(Tool):
    name = "crash"
    description = "Always fails."
    parameters = {"type": "object", "properties": {}}
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments, context):
        raise ToolExecutionError("boom")


class BigOutputTool(Tool):
    name = "big"
    description = "Returns a lot of output."
    parameters = {"type": "object", "properties": {}}
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments, context):
        return ToolResult.success("y" * 500)


class FlakyTool(Tool):
    name = "flaky"
    description = "Fails once, then succeeds."
    parameters = {"type": "object", "properties": {}}
    permission_level = PermissionLevel.SAFE

    def __init__(self):
        self.calls = 0

    async def run(self, arguments, context):
        self.calls += 1
        if self.calls == 1:
            raise ToolError("temporary failure", retryable=True)
        return ToolResult.success("recovered")


def make_runner(tools, *, mode="guard", interactive=True, limits=None, audit=None, approvals=None):
    registry = ToolRegistry()
    for tool in tools:
        registry.register(tool)
    permissions = PermissionManager(mode=mode, approvals=approvals)
    return ToolRunner(
        registry,
        permissions=permissions,
        limits=limits or RunnerLimits(tool_retries=0),
        audit=audit,
        interactive=interactive,
    )


@pytest.fixture
def context(tmp_path: Path) -> ToolContext:
    return ToolContext(workspace_root=tmp_path, run_id="run-runner")


# --------------------------------------------------------------------------
# lookup + validation
# --------------------------------------------------------------------------
def test_runner_unknown_tool(context):
    runner = make_runner([], mode="auto")
    outcome = run(runner.run_call("ghost", {}, context=context))
    assert not outcome.ok
    assert "Unknown tool" in (outcome.error or "")


def test_runner_invalid_arguments(context):
    runner = make_runner([SafeTool()], mode="auto")
    outcome = run(runner.run_call("safe", {}, context=context))
    assert not outcome.ok
    assert "invalid arguments for 'safe'" in (outcome.error or "")


# --------------------------------------------------------------------------
# permissions
# --------------------------------------------------------------------------
def test_runner_safe_call_auto_approved(context):
    runner = make_runner([SafeTool()], mode="guard")
    outcome = run(runner.run_call("safe", {"value": "hi"}, context=context))
    assert outcome.ok
    assert outcome.approval == "auto"
    assert outcome.output == "ok:hi"


def test_runner_non_interactive_reports_require_approval(context):
    runner = make_runner([RiskyTool()], mode="guard", interactive=False)
    outcome = run(runner.run_call("risky", {}, context=context))
    assert not outcome.ok
    assert not outcome.denied
    assert outcome.approval == "require_approval"
    assert "require_approval" in (outcome.error or "")


def test_runner_deny_all_policy(context):
    runner = make_runner([SafeTool()], mode="deny")
    outcome = run(runner.run_call("safe", {"value": "hi"}, context=context))
    assert not outcome.ok
    assert outcome.denied
    assert "deny" in (outcome.error or "")


def test_runner_interactive_approval_grants(context):
    async def scenario():
        broker = ApprovalBroker(timeout=2.0)
        runner = make_runner([RiskyTool()], interactive=True, approvals=broker)
        events: list[tuple[str, dict]] = []

        async def on_event(type_, message, data):
            events.append((type_, data))

        task = asyncio.create_task(
            runner.run_call("risky", {"password": "s3cr3t"}, context=context, on_event=on_event)
        )
        for _ in range(50):
            await asyncio.sleep(0)
            if broker.pending():
                break
        record = broker.pending()[0]
        assert record.arguments == {"password": "s3cr3t"}
        broker.resolve(record.id, True, decided_by="tester", note="ok")
        return await task, events

    outcome, events = run(scenario())
    assert outcome.ok
    assert outcome.approval == ApprovalStatus.APPROVED.value
    types = [e[0] for e in events]
    assert "approval_request" in types and "approval_resolved" in types
    request_data = next(data for type_, data in events if type_ == "approval_request")
    assert request_data["arguments"]["password"] == "***redacted***"


def test_runner_interactive_approval_denies(context):
    async def scenario():
        broker = ApprovalBroker(timeout=2.0)
        runner = make_runner([RiskyTool()], interactive=True, approvals=broker)
        task = asyncio.create_task(runner.run_call("risky", {}, context=context))
        for _ in range(50):
            await asyncio.sleep(0)
            if broker.pending():
                break
        broker.resolve(broker.pending()[0].id, False, note="nope")
        return await task

    outcome = run(scenario())
    assert not outcome.ok
    assert outcome.denied
    assert "denied" in (outcome.error or "")


# --------------------------------------------------------------------------
# execution limits
# --------------------------------------------------------------------------
def test_runner_output_truncation(context):
    runner = make_runner(
        [BigOutputTool()], mode="auto", limits=RunnerLimits(max_output_bytes=10, tool_retries=0)
    )
    outcome = run(runner.run_call("big", {}, context=context))
    assert outcome.ok
    assert "truncated at 10 bytes" in outcome.output


def test_runner_tool_timeout(context):
    runner = make_runner(
        [SlowTool()], mode="auto", limits=RunnerLimits(tool_timeout=0.1, tool_retries=0)
    )
    outcome = run(runner.run_call("slow", {}, context=context))
    assert not outcome.ok
    assert "time limit" in (outcome.error or "")


def test_runner_tool_failure(context):
    runner = make_runner([CrashTool()], mode="auto")
    outcome = run(runner.run_call("crash", {}, context=context))
    assert not outcome.ok
    assert "failed: boom" in (outcome.error or "")


def test_runner_retries_retryable_failure(context):
    tool = FlakyTool()
    runner = make_runner([tool], mode="auto", limits=RunnerLimits(tool_retries=1))
    outcome = run(runner.run_call("flaky", {}, context=context))
    assert outcome.ok
    assert outcome.output == "recovered"
    assert tool.calls == 2


def test_runner_no_retry_when_disabled(context):
    tool = FlakyTool()
    runner = make_runner([tool], mode="auto", limits=RunnerLimits(tool_retries=0))
    outcome = run(runner.run_call("flaky", {}, context=context))
    assert not outcome.ok
    assert tool.calls == 1


# --------------------------------------------------------------------------
# auditing + cancellation + scoping
# --------------------------------------------------------------------------
def test_runner_audit_records_and_redacts(context):
    audit = AuditLog()
    runner = make_runner([RiskyTool()], mode="auto", audit=audit)
    outcome = run(runner.run_call("risky", {"password": "s3cr3t"}, context=context))
    assert outcome.ok
    entries = audit.recent()
    assert len(entries) == 1
    summary = entries[0].summary()
    assert summary["tool"] == "risky"
    assert summary["arguments"]["password"] == "***redacted***"


def test_runner_cancellation_raises(context):
    runner = make_runner([SafeTool()], mode="auto")
    token = CancellationToken()
    token.cancel()
    with pytest.raises(AgentCancelled):
        run(runner.run_call("safe", {"value": "x"}, context=context, token=token))


def test_runner_with_registry_shares_services(context):
    runner = make_runner([SafeTool()], mode="auto")
    scoped = runner.with_registry(ToolRegistry())
    assert scoped.permissions is runner.permissions
    assert scoped.registry.names() == []
