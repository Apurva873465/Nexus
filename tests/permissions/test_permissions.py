"""Tests for the permission levels, decisions and policies."""

from __future__ import annotations

import asyncio

import pytest

from core.permissions.base import (
    Decision,
    PermissionDecision,
    PermissionLevel,
    PermissionRequest,
)
from core.permissions.policy import (
    AllowAllPolicy,
    DefaultPolicy,
    DenyAllPolicy,
)


def run(coro):
    return asyncio.run(coro)


def request(tool: str, level: PermissionLevel) -> PermissionRequest:
    return PermissionRequest(tool_name=tool, level=level)


def test_permission_level_ordering():
    assert PermissionLevel.SAFE < PermissionLevel.LOW < PermissionLevel.MODERATE
    assert PermissionLevel.MODERATE < PermissionLevel.HIGH < PermissionLevel.CRITICAL
    assert str(PermissionLevel.HIGH) == "high"


def test_permission_decision_properties():
    allow = PermissionDecision(Decision.ALLOW, "ok")
    assert allow.allowed and not allow.needs_approval and not allow.denied
    hold = PermissionDecision(Decision.REQUIRE_APPROVAL, "hold")
    assert hold.needs_approval and not hold.allowed and not hold.denied
    deny = PermissionDecision(Decision.DENY, "no")
    assert deny.denied and not deny.allowed and not deny.needs_approval


def test_default_policy_auto_approves_below_threshold():
    policy = DefaultPolicy(auto_approve_max=PermissionLevel.MODERATE)
    for level in (PermissionLevel.SAFE, PermissionLevel.LOW, PermissionLevel.MODERATE):
        decision = run(policy.evaluate(request("t", level)))
        assert decision.decision is Decision.ALLOW


def test_default_policy_holds_high_risk():
    policy = DefaultPolicy(auto_approve_max=PermissionLevel.MODERATE)
    for level in (PermissionLevel.HIGH, PermissionLevel.CRITICAL):
        decision = run(policy.evaluate(request("t", level)))
        assert decision.decision is Decision.REQUIRE_APPROVAL


def test_default_policy_denied_tools():
    policy = DefaultPolicy(denied_tools={"rm"})
    decision = run(policy.evaluate(request("rm", PermissionLevel.SAFE)))
    assert decision.decision is Decision.DENY
    assert "denied" in decision.reason


def test_default_policy_allowed_tools_whitelist():
    policy = DefaultPolicy(allowed_tools={"calculate"})
    assert run(policy.evaluate(request("calculate", PermissionLevel.SAFE))).allowed
    assert run(policy.evaluate(request("read_file", PermissionLevel.LOW))).denied


def test_default_policy_describe():
    policy = DefaultPolicy(auto_approve_max=PermissionLevel.LOW, denied_tools={"x"})
    info = policy.describe()
    assert info["policy"] == "DefaultPolicy"
    assert info["auto_approve_max"] == "LOW"
    assert info["denied_tools"] == ["x"]


def test_allow_all_policy_allows_critical():
    policy = AllowAllPolicy()
    assert run(policy.evaluate(request("danger", PermissionLevel.CRITICAL))).allowed


def test_deny_all_policy_denies_everything():
    policy = DenyAllPolicy()
    decision = run(policy.evaluate(request("safe", PermissionLevel.SAFE)))
    assert decision.decision is Decision.DENY
    assert not decision.allowed
