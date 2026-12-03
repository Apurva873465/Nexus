"""Phase 10 tests: the memory tools (direct execution + guardrails)."""

from __future__ import annotations

import asyncio

import pytest

from core.execution.runtime import ToolRuntime
from core.permissions.base import PermissionLevel
from core.tools.base import ToolContext
from core.tools.errors import ToolExecutionError
from core.tools.memory import MEMORY_TOOLS


def _run(tool, context: ToolContext, **arguments):
    return asyncio.run(tool.timed_run(arguments, context))


def test_tool_catalog():
    assert len(MEMORY_TOOLS) == 20
    names = {t.name for t in (cls() for cls in MEMORY_TOOLS)}
    assert "memory_status" in names and "remember" in names and "build_project_context" in names
    for cls in MEMORY_TOOLS:
        tool = cls()
        assert tool.category == "memory"
        assert tool.run_timeout == 60.0
        assert tool.permission_level in (PermissionLevel.SAFE, PermissionLevel.MODERATE)


def test_status_and_read_tools_empty(memory_context: ToolContext):
    status = _run(next(c() for c in MEMORY_TOOLS if c.name == "memory_status"), memory_context)
    assert status.ok and status.data["engine"]["counts"]["entries"] == 0

    projects = _run(next(c() for c in MEMORY_TOOLS if c.name == "list_projects"), memory_context)
    assert projects.ok and projects.data == []


def test_remember_recall_update_forget(memory_context: ToolContext):
    remember = next(c() for c in MEMORY_TOOLS if c.name == "remember")
    recall = next(c() for c in MEMORY_TOOLS if c.name == "recall_memory")
    update = next(c() for c in MEMORY_TOOLS if c.name == "update_memory")
    forget = next(c() for c in MEMORY_TOOLS if c.name == "forget_memory")

    created = _run(remember, memory_context, text="Caches live on D", project="nexus", tags=["storage"])
    assert created.ok
    memory_id = created.data["id"]

    hits = _run(recall, memory_context, query="caches", project="nexus")
    assert hits.ok and hits.data and hits.data[0]["entry"]["id"] == memory_id

    updated = _run(update, memory_context, id=memory_id, text="Caches stay on D")
    assert updated.ok and updated.data["text"] == "Caches stay on D"

    assert _run(forget, memory_context, id=memory_id).ok
    assert _run(recall, memory_context, query="caches").data == []
    with pytest.raises(ToolExecutionError):
        _run(forget, memory_context, id=memory_id)


def test_project_tools(memory_context: ToolContext):
    upsert = next(c() for c in MEMORY_TOOLS if c.name == "upsert_project")
    get = next(c() for c in MEMORY_TOOLS if c.name == "get_project")
    listing = next(c() for c in MEMORY_TOOLS if c.name == "list_projects")
    delete = next(c() for c in MEMORY_TOOLS if c.name == "delete_project")

    assert _run(upsert, memory_context, name="nexus", title="Nexus").ok
    assert _run(get, memory_context, name="nexus").data["found"] is True
    assert _run(get, memory_context, name="ghost").data["found"] is False
    assert _run(listing, memory_context).data[0]["name"] == "nexus"
    assert _run(delete, memory_context, name="nexus").ok
    with pytest.raises(ToolExecutionError):
        _run(delete, memory_context, name="nexus")


def test_preferences_config_and_context(memory_context: ToolContext):
    set_pref = next(c() for c in MEMORY_TOOLS if c.name == "set_preference")
    list_pref = next(c() for c in MEMORY_TOOLS if c.name == "list_preferences")
    set_cfg = next(c() for c in MEMORY_TOOLS if c.name == "set_config")
    list_cfg = next(c() for c in MEMORY_TOOLS if c.name == "list_config")
    build = next(c() for c in MEMORY_TOOLS if c.name == "build_project_context")
    upsert = next(c() for c in MEMORY_TOOLS if c.name == "upsert_project")
    remember = next(c() for c in MEMORY_TOOLS if c.name == "remember")

    _run(upsert, memory_context, name="nexus", title="Nexus")
    _run(remember, memory_context, text="Phase 10 adds memory", project="nexus")
    _run(set_pref, memory_context, key="theme", value="dark")
    _run(set_cfg, memory_context, key="pytest", value="-q")

    assert _run(list_pref, memory_context).data[0]["key"] == "theme"
    assert _run(list_cfg, memory_context).data[0]["key"] == "pytest"

    context = _run(build, memory_context, query="memory", project="nexus")
    assert context.ok
    assert context.data["project"]["name"] == "nexus"
    assert context.data["memories"]
    assert "Nexus" in context.output


def test_tasks_skill_and_conversation_tools(memory_context: ToolContext):
    record_task = next(c() for c in MEMORY_TOOLS if c.name == "record_task")
    list_tasks = next(c() for c in MEMORY_TOOLS if c.name == "list_tasks")
    record_skill = next(c() for c in MEMORY_TOOLS if c.name == "record_skill_usage")
    list_skill = next(c() for c in MEMORY_TOOLS if c.name == "list_skill_usage")
    record_turn = next(c() for c in MEMORY_TOOLS if c.name == "record_conversation_turn")
    get_conv = next(c() for c in MEMORY_TOOLS if c.name == "get_conversation")

    assert _run(record_task, memory_context, title="Build phase 10", project="nexus").ok
    assert _run(list_tasks, memory_context, project="nexus").data[0]["title"] == "Build phase 10"
    assert _run(record_skill, memory_context, skill="memory-management", project="nexus").ok
    assert _run(list_skill, memory_context, project="nexus").data[0]["skill"] == "memory-management"
    assert _run(record_turn, memory_context, content="hello", project="nexus", session_id="s1").ok
    assert _run(get_conv, memory_context, session_id="s1").data[0]["content"] == "hello"


def test_tools_require_studio():
    context = ToolContext(workspace_root=".", run_id="x", metadata={"runtime": ToolRuntime()})
    with pytest.raises(ToolExecutionError):
        _run(next(c() for c in MEMORY_TOOLS if c.name == "memory_status"), context)
