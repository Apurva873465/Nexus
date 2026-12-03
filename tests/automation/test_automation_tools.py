"""Phase 8 tests: the eight automation tools."""

from __future__ import annotations

import asyncio

import pytest

from core.automation import BROWSER_ACTIONS, DESKTOP_ACTIONS
from core.permissions.base import PermissionLevel
from core.tools import AUTOMATION_TOOLS, build_registry
from core.tools.automation import (
    BROWSER_CAPTURE_ACTIONS,
    BROWSER_INTERACT_ACTIONS,
    BROWSER_NAVIGATE_ACTIONS,
    BROWSER_READ_ACTIONS,
    BROWSER_SESSION_ACTIONS,
    DESKTOP_CONTROL_ACTIONS,
    DESKTOP_SCREEN_ACTIONS,
    AutomationStatusTool,
    BrowserCaptureTool,
    BrowserInteractTool,
    BrowserNavigateTool,
    BrowserReadTool,
    BrowserSessionTool,
    DesktopControlTool,
    DesktopScreenTool,
)
from core.tools.base import ToolContext
from core.tools.errors import ToolExecutionError, ToolValidationError

EXPECTED_NAMES = {
    "automation_status",
    "browser_session",
    "browser_navigate",
    "browser_interact",
    "browser_read",
    "browser_capture",
    "desktop_control",
    "desktop_screen",
}


def test_eight_tools_are_defined():
    assert {cls.name for cls in AUTOMATION_TOOLS} == EXPECTED_NAMES
    assert len(AUTOMATION_TOOLS) == 8


def test_registry_contains_all_automation_tools():
    names = set(build_registry().names())
    assert EXPECTED_NAMES <= names


def test_action_groups_cover_the_browser_vocabulary():
    grouped = (
        *BROWSER_SESSION_ACTIONS,
        *BROWSER_NAVIGATE_ACTIONS,
        *BROWSER_INTERACT_ACTIONS,
        *BROWSER_READ_ACTIONS,
        *BROWSER_CAPTURE_ACTIONS,
    )
    assert sorted(grouped) == sorted(BROWSER_ACTIONS)


def test_action_groups_cover_the_desktop_vocabulary():
    grouped = (*DESKTOP_CONTROL_ACTIONS, *DESKTOP_SCREEN_ACTIONS)
    assert sorted(grouped) == sorted(DESKTOP_ACTIONS)


def test_mutating_tools_are_high_risk_read_only_are_safe():
    assert BrowserSessionTool.permission_level == PermissionLevel.HIGH
    assert BrowserNavigateTool.permission_level == PermissionLevel.HIGH
    assert BrowserInteractTool.permission_level == PermissionLevel.HIGH
    assert DesktopControlTool.permission_level == PermissionLevel.HIGH
    assert BrowserReadTool.permission_level == PermissionLevel.SAFE
    assert AutomationStatusTool.permission_level == PermissionLevel.SAFE
    assert BrowserCaptureTool.permission_level == PermissionLevel.MODERATE
    assert DesktopScreenTool.permission_level == PermissionLevel.MODERATE


def test_browser_tool_dispatches(automation_context, browser_worker):
    result = asyncio.run(
        BrowserNavigateTool().run(
            {"action": "navigate", "params": {"url": "https://example.com"}},
            automation_context,
        )
    )
    assert result.ok
    assert result.output == "navigate ok"
    assert browser_worker.calls == [("navigate", {"url": "https://example.com"})]


def test_desktop_tool_dispatches(automation_context, desktop_worker):
    result = asyncio.run(
        DesktopControlTool().run({"action": "click", "params": {"x": 1, "y": 2}}, automation_context)
    )
    assert result.ok
    assert desktop_worker.calls == [("click", {"x": 1, "y": 2})]


def test_tool_rejects_unknown_action(automation_context):
    with pytest.raises(ToolValidationError):
        asyncio.run(BrowserNavigateTool().run({"action": "teleport"}, automation_context))


def test_tool_without_runtime_raises(tmp_path):
    context = ToolContext(workspace_root=tmp_path)
    with pytest.raises(ToolExecutionError):
        asyncio.run(
            BrowserNavigateTool().run({"action": "navigate", "params": {}}, context)
        )


def test_worker_failure_raises_tool_error(failing_context):
    with pytest.raises(ToolExecutionError):
        asyncio.run(
            BrowserNavigateTool().run(
                {"action": "navigate", "params": {"url": "https://x"}}, failing_context
            )
        )


def test_read_tool_risk_is_safe(automation_context):
    assert BrowserReadTool().assess_risk({"action": "get_text"}, automation_context).risky is False


def test_navigate_risk_is_flagged(automation_context):
    risk = BrowserNavigateTool().assess_risk(
        {"action": "navigate", "params": {"url": "https://x.com"}}, automation_context
    )
    assert risk.risky is True


def test_desktop_screen_risk_is_safe(automation_context):
    tool = DesktopScreenTool()
    assert tool.assess_risk({"action": "position"}, automation_context).risky is False
    assert tool.assess_risk({"action": "screenshot"}, automation_context).risky is True


def test_status_tool_reports_catalog(automation_context):
    result = asyncio.run(AutomationStatusTool().run({}, automation_context))
    assert result.ok
    assert result.data["enabled"] is True
    assert len(result.data["browser"]["actions"]) == len(BROWSER_ACTIONS)
    assert len(result.data["desktop"]["actions"]) == len(DESKTOP_ACTIONS)


def test_status_tool_without_studio(tmp_path):
    context = ToolContext(workspace_root=tmp_path)
    result = asyncio.run(AutomationStatusTool().run({}, context))
    assert result.ok
    assert result.data["enabled"] is False
