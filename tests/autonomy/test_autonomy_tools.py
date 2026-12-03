"""Phase 13 tests: the autonomy tools (direct execution + guardrails)."""

from __future__ import annotations

import asyncio

import pytest

from core.execution.runtime import ToolRuntime
from core.permissions.base import PermissionLevel
from core.tools.autonomy import AUTONOMY_TOOLS
from core.tools.base import ToolContext
from core.tools.errors import ToolExecutionError


def _tool(name: str):
    return next(cls() for cls in AUTONOMY_TOOLS if cls.name == name)


def _run(tool, context: ToolContext, **arguments):
    return asyncio.run(tool.timed_run(arguments, context))


def test_tool_catalog():
    assert len(AUTONOMY_TOOLS) == 24
    names = {cls.name for cls in AUTONOMY_TOOLS}
    assert {
        "autonomy_status",
        "coordinate_agents",
        "run_workflow",
        "submit_workflow",
        "schedule_workflow",
        "diagnose_error",
        "marketplace_install",
        "load_plugins",
        "remote_status",
    } <= names

    for cls in AUTONOMY_TOOLS:
        tool = cls()
        assert tool.category == "autonomy"
        assert tool.permission_level in (
            PermissionLevel.SAFE,
            PermissionLevel.MODERATE,
            PermissionLevel.HIGH,
        )

    assert _tool("autonomy_status").permission_level == PermissionLevel.SAFE
    assert _tool("coordinate_agents").permission_level == PermissionLevel.MODERATE
    assert _tool("marketplace_install").permission_level == PermissionLevel.HIGH


def test_tools_require_studio():
    context = ToolContext(workspace_root=".", run_id="x", metadata={"runtime": ToolRuntime()})
    with pytest.raises(ToolExecutionError):
        _run(_tool("autonomy_status"), context)


def test_introspection_tools(autonomy_context: ToolContext):
    status = _run(_tool("autonomy_status"), autonomy_context)
    assert status.ok and status.data["specialists"]

    specialists = _run(_tool("list_specialists"), autonomy_context)
    assert specialists.ok and len(specialists.data) == 5

    workflows = _run(_tool("list_workflows"), autonomy_context)
    assert workflows.ok and workflows.data

    remote = _run(_tool("remote_status"), autonomy_context)
    assert remote.ok and remote.data["enabled"] is False


def test_plan_and_diagnose_tools(autonomy_context: ToolContext):
    plan = _run(_tool("plan_delegations"), autonomy_context, message="Research X then code Y")
    assert plan.ok
    assert [d["role"] for d in plan.data] == ["research", "coding"]

    diagnosis = _run(
        _tool("diagnose_error"),
        autonomy_context,
        error="ModuleNotFoundError: No module named 'x'",
    )
    assert diagnosis.ok and diagnosis.data["category"] == "missing_dependency"


def test_job_tools(autonomy_context: ToolContext):
    submit = _tool("submit_workflow")
    get = _tool("get_job")
    listing = _tool("list_jobs")
    delete = _tool("delete_job")

    async def scenario():
        result = await submit.timed_run({"workflow_id": "research-report"}, autonomy_context)
        assert result.ok
        job_id = result.data["id"]

        studio = autonomy_context.metadata["runtime"].autonomy
        await studio.jobs.wait(job_id)

        got = await get.timed_run({"id": job_id}, autonomy_context)
        assert got.ok and got.data["found"] is True

        jobs = await listing.timed_run({}, autonomy_context)
        assert jobs.ok and any(j["id"] == job_id for j in jobs.data)

        deleted = await delete.timed_run({"id": job_id}, autonomy_context)
        assert deleted.ok

    asyncio.run(scenario())

    missing = _run(_tool("get_job"), autonomy_context, id="ghost")
    assert missing.ok and missing.data["found"] is False


def test_schedule_tools(autonomy_context: ToolContext):
    schedule = _tool("schedule_workflow")
    listing = _tool("list_schedules")
    toggle = _tool("set_schedule_enabled")
    remove = _tool("unschedule_workflow")

    async def scenario():
        created = await schedule.timed_run(
            {"workflow_id": "research-report", "interval_seconds": 60}, autonomy_context
        )
        assert created.ok
        schedule_id = created.data["id"]

        listed = await listing.timed_run({}, autonomy_context)
        assert listed.ok and any(e["id"] == schedule_id for e in listed.data)

        paused = await toggle.timed_run(
            {"id": schedule_id, "enabled": False}, autonomy_context
        )
        assert paused.ok and paused.data["enabled"] is False

        removed = await remove.timed_run({"id": schedule_id}, autonomy_context)
        assert removed.ok

    asyncio.run(scenario())


def test_marketplace_and_plugin_tools(autonomy_context: ToolContext):
    assert _run(_tool("marketplace_list"), autonomy_context).data == []
    assert _run(_tool("marketplace_search"), autonomy_context, query="x").data == []
    assert _run(_tool("list_plugins"), autonomy_context).data == []
    assert _run(_tool("load_plugins"), autonomy_context).data == []


def test_marketplace_install_unknown_raises(autonomy_context: ToolContext):
    with pytest.raises(ToolExecutionError):
        _run(_tool("marketplace_install"), autonomy_context, id="ghost")
