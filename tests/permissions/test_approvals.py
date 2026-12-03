"""Phase 5 tests: risk assessment, guard policy, permission manager and the
approval broker (including secret redaction and history persistence)."""

from __future__ import annotations

import asyncio
import copy

import pytest

from core.permissions.approvals import (
    ApprovalBroker,
    ApprovalRecord,
    ApprovalStatus,
    redact_arguments,
)
from core.permissions.base import Decision, PermissionLevel, PermissionRequest
from core.permissions.manager import PermissionManager, PermissionMode, PolicyPermissions
from core.permissions.policy import (
    AllowAllPolicy,
    DefaultPolicy,
    DenyAllPolicy,
    GuardedPolicy,
    ReadOnlyPolicy,
)
from core.permissions.risk import RiskAssessment


def run(coro):
    return asyncio.run(coro)


def request(tool: str, level: PermissionLevel, *, risky: bool = False, reason: str = ""):
    return PermissionRequest(
        tool_name=tool, level=level, risky=risky, risk_reason=reason
    )


# --------------------------------------------------------------------------
# risk + redaction
# --------------------------------------------------------------------------
def test_risk_assessment_helpers():
    safe = RiskAssessment.safe()
    assert not safe.risky and safe.reason == ""
    risky = RiskAssessment.at_risk("could delete data")
    assert risky.risky and risky.reason == "could delete data"


def test_redact_arguments_masks_secrets_recursively():
    arguments = {
        "path": "notes.txt",
        "api_key": "sk-secret",
        "token": "abc",
        "nested": {"password": "hunter2", "keep": 1},
        "list": [1, 2, 3],
    }
    redacted = redact_arguments(arguments)
    assert redacted["path"] == "notes.txt"
    assert redacted["api_key"] == "***redacted***"
    assert redacted["token"] == "***redacted***"
    assert redacted["nested"]["password"] == "***redacted***"
    assert redacted["nested"]["keep"] == 1
    assert redact_arguments(None) == {}


# --------------------------------------------------------------------------
# GuardedPolicy
# --------------------------------------------------------------------------
def test_guard_policy_allows_non_risky():
    policy = GuardedPolicy()
    decision = run(policy.evaluate(request("write_file", PermissionLevel.MODERATE)))
    assert decision.decision is Decision.ALLOW


def test_guard_policy_holds_risky_calls():
    policy = GuardedPolicy()
    decision = run(
        policy.evaluate(request("delete_file", PermissionLevel.HIGH, risky=True, reason="deletes"))
    )
    assert decision.decision is Decision.REQUIRE_APPROVAL
    assert decision.reason == "deletes"


def test_guard_policy_risk_default_reason():
    policy = GuardedPolicy()
    decision = run(policy.evaluate(request("run_command", PermissionLevel.HIGH, risky=True)))
    assert decision.decision is Decision.REQUIRE_APPROVAL
    assert "can put you at risk" in decision.reason


def test_guard_policy_denied_and_allowed_lists():
    denied = GuardedPolicy(denied_tools={"rm"})
    assert run(denied.evaluate(request("rm", PermissionLevel.SAFE))).denied
    allowed = GuardedPolicy(allowed_tools={"calculate"})
    assert run(allowed.evaluate(request("calculate", PermissionLevel.SAFE))).allowed
    assert run(allowed.evaluate(request("read_file", PermissionLevel.LOW))).denied


def test_guard_policy_describe():
    info = GuardedPolicy(denied_tools={"x"}).describe()
    assert info["mode"] == "guard" and info["denied_tools"] == ["x"]


# --------------------------------------------------------------------------
# ReadOnlyPolicy
# --------------------------------------------------------------------------
def test_read_only_policy_blocks_side_effects():
    policy = ReadOnlyPolicy()
    assert run(policy.evaluate(request("read_file", PermissionLevel.LOW))).allowed
    assert run(policy.evaluate(request("write_file", PermissionLevel.MODERATE))).denied


# --------------------------------------------------------------------------
# PermissionManager
# --------------------------------------------------------------------------
def test_manager_default_mode_is_guard():
    manager = PermissionManager()
    assert manager.mode is PermissionMode.GUARD
    assert isinstance(manager.policy, GuardedPolicy)
    assert manager.describe()["mode"] == "guard"


def test_manager_mode_switch_builds_expected_policy():
    manager = PermissionManager()
    manager.set_mode("auto")
    assert isinstance(manager.policy, AllowAllPolicy)
    manager.set_mode("read_only")
    assert isinstance(manager.policy, ReadOnlyPolicy)
    manager.set_mode("deny")
    assert isinstance(manager.policy, DenyAllPolicy)
    manager.set_mode("ask")
    assert isinstance(manager.policy, DefaultPolicy)


def test_manager_ask_threshold_rebuilds_on_change():
    manager = PermissionManager(mode="ask", auto_approve_max="LOW")
    manager.set_auto_approve_max("HIGH")
    decision = run(manager.policy.evaluate(request("t", PermissionLevel.MODERATE)))
    assert decision.allowed


def test_manager_denied_and_allowed_tools():
    manager = PermissionManager(mode="guard")
    manager.set_denied_tools(["rm", "shutdown"])
    assert manager.denied_tools == ["rm", "shutdown"]
    manager.set_allowed_tools(["calculate"])
    assert manager.allowed_tools == ["calculate"]
    manager.set_allowed_tools(None)
    assert manager.allowed_tools is None


def test_policy_permissions_adapter():
    adapter = PolicyPermissions(AllowAllPolicy())
    decision = run(adapter.policy.evaluate(request("x", PermissionLevel.CRITICAL)))
    assert decision.allowed
    assert adapter.describe()["policy"] == "AllowAllPolicy"


# --------------------------------------------------------------------------
# ApprovalBroker
# --------------------------------------------------------------------------
class FakeHistory:
    """In-memory ApprovalHistory sink used to verify persistence."""

    def __init__(self) -> None:
        self.records: dict[str, ApprovalRecord] = {}

    def record(self, record: ApprovalRecord) -> None:
        self.records[record.id] = copy.deepcopy(record)

    def update(self, record: ApprovalRecord) -> None:
        self.records[record.id] = copy.deepcopy(record)

    def list(self, *, limit: int = 50, status: ApprovalStatus | None = None):
        records = list(self.records.values())
        if status is not None:
            records = [r for r in records if r.status is status]
        return records[:limit]


def test_broker_approve_flow_emits_event():
    async def scenario():
        broker = ApprovalBroker(timeout=2.0)
        seen: list[str] = []

        async def on_event(record: ApprovalRecord) -> None:
            seen.append(record.id)

        task = asyncio.create_task(
            broker.request(
                tool_name="delete_file",
                level="HIGH",
                reason="deletes a file",
                on_event=on_event,
            )
        )
        for _ in range(50):
            await asyncio.sleep(0)
            if broker.pending():
                break
        pending = broker.pending()
        assert len(pending) == 1
        request_id = pending[0].id
        assert seen == [request_id]
        assert broker.resolve(request_id, True, decided_by="tester", note="looks fine")
        decision = await task
        assert decision.approved
        assert decision.status is ApprovalStatus.APPROVED
        assert decision.decided_by == "tester"
        return broker, request_id

    broker, request_id = run(scenario())
    assert broker.pending() == []
    assert broker.get(request_id).status is ApprovalStatus.APPROVED


def test_broker_deny_flow():
    async def scenario():
        broker = ApprovalBroker(timeout=2.0)
        task = asyncio.create_task(
            broker.request(tool_name="run_command", level="HIGH", reason="shell")
        )
        for _ in range(50):
            await asyncio.sleep(0)
            if broker.pending():
                break
        broker.resolve(broker.pending()[0].id, False, note="no")
        return await task

    decision = run(scenario())
    assert not decision.approved
    assert decision.status is ApprovalStatus.DENIED


def test_broker_timeout_expires_and_denies():
    async def scenario():
        broker = ApprovalBroker(timeout=0.05)
        return await broker.request(tool_name="wipe", level="CRITICAL", reason="danger")

    decision = run(scenario())
    assert not decision.approved
    assert decision.status is ApprovalStatus.EXPIRED


def test_broker_resolve_unknown_and_twice():
    async def scenario():
        broker = ApprovalBroker(timeout=2.0)
        assert broker.resolve("missing", True) is False
        task = asyncio.create_task(broker.request(tool_name="t", level="HIGH", reason="r"))
        for _ in range(50):
            await asyncio.sleep(0)
            if broker.pending():
                break
        request_id = broker.pending()[0].id
        assert broker.resolve(request_id, True) is True
        assert broker.resolve(request_id, True) is False
        await task

    run(scenario())


def test_broker_persists_to_history():
    async def scenario():
        history = FakeHistory()
        broker = ApprovalBroker(timeout=2.0, history=history)
        task = asyncio.create_task(broker.request(tool_name="t", level="HIGH", reason="r"))
        for _ in range(50):
            await asyncio.sleep(0)
            if broker.pending():
                break
        request_id = broker.pending()[0].id
        broker.resolve(request_id, True)
        await task
        return broker, history, request_id

    broker, history, request_id = run(scenario())
    assert history.records[request_id].status is ApprovalStatus.APPROVED
    listed = broker.history_records()
    assert [r.id for r in listed] == [request_id]


def test_broker_history_records_from_memory_without_sink():
    async def scenario():
        broker = ApprovalBroker(timeout=0.05)
        await broker.request(tool_name="a", level="HIGH", reason="r")
        return broker

    broker = run(scenario())
    records = broker.history_records(status=ApprovalStatus.EXPIRED)
    assert len(records) == 1
    assert records[0].tool_name == "a"


def test_approval_record_summary_redacts_arguments():
    record = ApprovalRecord(
        id="x", tool_name="t", level="HIGH", arguments={"api_key": "secret", "path": "a"}
    )
    summary = record.summary()
    assert summary["status"] == "pending"
    assert summary["arguments"]["api_key"] == "***redacted***"
    assert summary["arguments"]["path"] == "a"
