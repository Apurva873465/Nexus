"""Phase 10 tests: the memory engine façade (categories, retrieval, context)."""

from __future__ import annotations

import pytest

from core.memory import MemoryEngine, MemoryKind, MemoryNotFoundError, MemoryValidationError


def test_remember_recall_update_forget(engine: MemoryEngine):
    entry = engine.remember(
        "All package caches are redirected to the D drive",
        project="nexus",
        tags=["storage"],
        importance=0.9,
    )
    assert entry.id and entry.kind is MemoryKind.NOTE
    hits = engine.recall("where do caches go", project="nexus")
    assert hits and hits[0].entry.id == entry.id

    updated = engine.update_memory(entry.id, text="Caches live on D", importance=1.0)
    assert updated.text == "Caches live on D" and updated.importance == 1.0
    assert engine.forget(entry.id) is True
    assert engine.recall("caches", project="nexus") == []


def test_remember_and_update_validation(engine: MemoryEngine):
    with pytest.raises(MemoryValidationError):
        engine.remember("   ")
    with pytest.raises(MemoryNotFoundError):
        engine.update_memory("ghost", text="x")
    with pytest.raises(MemoryNotFoundError):
        engine.update_task("ghost", status="done")


def test_project_lifecycle(engine: MemoryEngine):
    engine.upsert_project("nexus", title="Nexus", description="Agent", tags=["ai"])
    engine.upsert_project("nexus", status="paused")
    project = engine.get_project("nexus")
    assert project.title == "Nexus" and project.status == "paused"
    assert [p.name for p in engine.list_projects()] == ["nexus"]
    assert engine.delete_project("nexus") is True
    assert engine.get_project("nexus") is None


def test_preferences_and_config(engine: MemoryEngine):
    engine.set_preference("theme", "dark", approved=True)
    engine.set_preference("editor", "vim", approved=False)
    assert engine.get_preference("theme").approved is True
    assert len(engine.list_preferences()) == 2
    engine.set_config("pytest", "-q")
    assert engine.get_config("pytest").value == "-q"
    assert len(engine.list_configs()) == 1


def test_tasks_and_skill_usage(engine: MemoryEngine):
    task = engine.record_task("Build phase 10", project="nexus", status="queued")
    engine.update_task(task.id, status="done", detail={"tests": 40})
    assert engine.get_task(task.id).status == "done"
    assert engine.list_tasks(project="nexus")[0].detail == {"tests": 40}
    engine.record_skill_usage("memory-management", project="nexus", task_id=task.id)
    assert len(engine.list_skill_usage(project="nexus")) == 1


def test_conversation(engine: MemoryEngine):
    engine.record_turn("hello", project="nexus", session_id="s1")
    engine.record_turn("hi there", role="assistant", project="nexus", session_id="s1")
    turns = engine.get_conversation(session_id="s1")
    assert [t.role.value for t in turns] == ["user", "assistant"]
    assert engine.clear_conversation(project="nexus") == 2


def test_build_context_assembles_everything(engine: MemoryEngine):
    engine.upsert_project("nexus", title="Nexus", description="Personal AI agent")
    engine.remember("Caches live on the D drive", project="nexus", tags=["storage"])
    engine.record_task("Build phase 10", project="nexus", status="done")
    engine.set_preference("theme", "dark", approved=True)
    engine.set_config("pytest", "-q")
    engine.record_turn("resume the nexus work", project="nexus", session_id="s1")

    context = engine.build_context("where are caches", project="nexus")
    assert context.project is not None and context.project.name == "nexus"
    assert context.memories and context.memories[0].entry.text.startswith("Caches")
    assert context.tasks and context.tasks[0].title == "Build phase 10"
    assert context.preferences and context.preferences[0].key == "theme"
    assert context.config and context.config[0].key == "pytest"
    assert context.conversation and context.conversation[0].content
    assert "Nexus" in context.text and "Caches" in context.text


def test_status_counts(engine: MemoryEngine):
    engine.remember("note")
    engine.upsert_project("p")
    status = engine.status()
    assert status["available"] is True
    assert status["counts"]["entries"] == 1
    assert status["counts"]["projects"] == 1
