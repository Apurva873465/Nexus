"""Phase 10 tests: the SQLite memory store."""

from __future__ import annotations

from pathlib import Path

from core.memory import (
    ConfigRecord,
    ConversationTurn,
    MemoryEntry,
    MemoryKind,
    PreferenceRecord,
    ProjectRecord,
    Role,
    SkillUsageRecord,
    SqliteStore,
    TaskRecord,
)


def test_conversation_roundtrip_and_clear(store: SqliteStore):
    turn = store.add_turn(
        ConversationTurn(project="p1", session_id="s1", role=Role.USER, content="hello")
    )
    assert turn.id and turn.created_at
    store.add_turn(
        ConversationTurn(project="p1", session_id="s1", role=Role.ASSISTANT, content="hi")
    )
    store.add_turn(
        ConversationTurn(project="p2", session_id="s2", role=Role.USER, content="other")
    )
    assert len(store.list_turns()) == 3
    assert len(store.list_turns(project="p1")) == 2
    assert len(store.list_turns(session_id="s1")) == 2
    assert store.clear_turns(project="p1") == 2
    assert len(store.list_turns()) == 1


def test_project_upsert_get_list_delete(store: SqliteStore):
    first = store.upsert_project(ProjectRecord(name="nexus", title="Nexus", tags=["ai"]))
    assert first.created_at == first.updated_at or first.created_at
    store.upsert_project(ProjectRecord(name="nexus", title="Nexus 2", status="paused"))
    got = store.get_project("nexus")
    assert got is not None and got.title == "Nexus 2" and got.status == "paused"
    assert got.created_at == first.created_at
    assert [p.name for p in store.list_projects()] == ["nexus"]
    assert store.delete_project("nexus") is True
    assert store.get_project("nexus") is None
    assert store.delete_project("nexus") is False


def test_preference_and_config_upsert(store: SqliteStore):
    store.upsert_preference(PreferenceRecord(key="theme", value="dark", approved=True))
    store.upsert_preference(PreferenceRecord(key="theme", value="light", approved=False))
    pref = store.get_preference("theme")
    assert pref.value == "light" and pref.approved is False
    assert store.delete_preference("theme") is True

    store.upsert_config(ConfigRecord(key="pytest", value="-q"))
    store.upsert_config(ConfigRecord(key="pytest", value="-x"))
    assert store.get_config("pytest").value == "-x"


def test_task_upsert_and_filter(store: SqliteStore):
    task = store.upsert_task(TaskRecord(project="p1", title="build", status="queued"))
    assert task.id
    store.upsert_task(task.model_copy(update={"status": "done"}))
    assert store.get_task(task.id).status == "done"
    store.upsert_task(TaskRecord(project="p2", title="other", status="queued"))
    assert len(store.list_tasks(project="p1")) == 1
    assert len(store.list_tasks(status="queued")) == 1
    assert store.delete_task(task.id) is True
    assert store.get_task(task.id) is None


def test_skill_usage_filters(store: SqliteStore):
    store.add_skill_usage(SkillUsageRecord(skill="memory-management", project="p1"))
    store.add_skill_usage(SkillUsageRecord(skill="document-creation", project="p2"))
    assert len(store.list_skill_usage()) == 2
    assert len(store.list_skill_usage(project="p1")) == 1
    assert len(store.list_skill_usage(skill="document-creation")) == 1


def test_entries_add_update_delete(store: SqliteStore):
    entry = store.add_entry(
        MemoryEntry(project="p1", kind=MemoryKind.NOTE, text="caches on D", tags=["storage"])
    )
    assert entry.id and entry.created_at
    updated = store.update_entry(entry.model_copy(update={"text": "caches stay on D"}))
    assert updated.text == "caches stay on D"
    assert store.get_entry(entry.id).text == "caches stay on D"
    assert len(store.list_entries(project="p1")) == 1
    assert len(store.list_entries(kind=MemoryKind.NOTE)) == 1
    assert store.delete_entry(entry.id) is True
    assert store.get_entry(entry.id) is None


def test_counts(store: SqliteStore):
    store.add_turn(ConversationTurn(content="x"))
    store.upsert_project(ProjectRecord(name="p1"))
    store.upsert_preference(PreferenceRecord(key="k", value="v"))
    store.upsert_config(ConfigRecord(key="c", value="v"))
    store.upsert_task(TaskRecord(title="t"))
    store.add_skill_usage(SkillUsageRecord(skill="s"))
    store.add_entry(MemoryEntry(text="m"))
    assert store.counts() == {
        "conversations": 1,
        "projects": 1,
        "preferences": 1,
        "tasks": 1,
        "skill_usage": 1,
        "config": 1,
        "entries": 1,
    }


def test_persistence_across_reopen(tmp_path: Path):
    db = tmp_path / "database" / "memory.sqlite3"
    first = SqliteStore(db)
    first.add_entry(MemoryEntry(project="p1", text="persisted"))
    first.close()

    second = SqliteStore(db)
    entries = second.list_entries()
    assert [e.text for e in entries] == ["persisted"]
    second.close()
