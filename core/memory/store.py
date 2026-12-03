"""Persistence for the memory system (Phase 10).

A small SQLite-backed store that owns its own SQLAlchemy engine and schema, so
the memory subsystem is self-contained and can be exercised without the backend
application. It persists the six memory categories from the roadmap —
conversations, projects, preferences, tasks, skill usage and technical config —
plus free-form :class:`~core.memory.schemas.MemoryEntry` notes.

:class:`MemoryStore` is the protocol the engine depends on; :class:`SqliteStore`
is the production implementation. Swapping in another backend (e.g. a hosted
database) only requires implementing the same methods.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from sqlalchemy import String, Text, create_engine, event, func, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from core.sqlite import apply_pragmas

from .schemas import (
    ConfigRecord,
    ConversationTurn,
    MemoryEntry,
    MemoryKind,
    PreferenceRecord,
    ProjectRecord,
    Role,
    SkillUsageRecord,
    TaskRecord,
)


def _now() -> str:
    """UTC timestamp in ISO-8601 form (matches the approval-history format)."""
    return datetime.now(timezone.utc).isoformat()


def _new_id() -> str:
    return uuid.uuid4().hex


def _dump(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _load(raw: str | None, fallback: Any) -> Any:
    if not raw:
        return fallback
    try:
        return json.loads(raw)
    except ValueError:
        return fallback


class MemoryBase(DeclarativeBase):
    """Declarative base for the memory tables (kept separate from the app)."""


class ConversationRow(MemoryBase):
    __tablename__ = "memory_conversations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    session_id: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    role: Mapped[str] = mapped_column(String(16), nullable=False, default="user")
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)
    meta: Mapped[str] = mapped_column(Text, nullable=False, default="{}")


class ProjectRow(MemoryBase):
    __tablename__ = "memory_projects"

    name: Mapped[str] = mapped_column(String(128), primary_key=True)
    title: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    root_path: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tags: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)


class PreferenceRow(MemoryBase):
    __tablename__ = "memory_preferences"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    scope: Mapped[str] = mapped_column(String(64), nullable=False, default="global")
    approved: Mapped[int] = mapped_column(nullable=False, default=0)
    source: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)


class TaskRow(MemoryBase):
    __tablename__ = "memory_tasks"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    title: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    detail: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)


class SkillUsageRow(MemoryBase):
    __tablename__ = "memory_skill_usage"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    skill: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    project: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    task_id: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    outcome: Mapped[str] = mapped_column(String(32), nullable=False, default="success")
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)


class ConfigRow(MemoryBase):
    __tablename__ = "memory_config"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False, default="")
    scope: Mapped[str] = mapped_column(String(64), nullable=False, default="global")
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)


class MemoryEntryRow(MemoryBase):
    __tablename__ = "memory_entries"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    project: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    kind: Mapped[str] = mapped_column(String(32), nullable=False, default="note")
    text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    tags: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    source: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    importance: Mapped[float] = mapped_column(nullable=False, default=0.5)
    created_at: Mapped[str] = mapped_column(String(40), nullable=False)
    updated_at: Mapped[str] = mapped_column(String(40), nullable=False)


def _turn(row: ConversationRow) -> ConversationTurn:
    return ConversationTurn(
        id=row.id,
        project=row.project,
        session_id=row.session_id,
        role=Role(row.role),
        content=row.content,
        created_at=row.created_at,
        metadata=_load(row.meta, {}),
    )


def _project(row: ProjectRow) -> ProjectRecord:
    return ProjectRecord(
        name=row.name,
        title=row.title,
        description=row.description,
        status=row.status,
        root_path=row.root_path,
        tags=_load(row.tags, []),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _preference(row: PreferenceRow) -> PreferenceRecord:
    return PreferenceRecord(
        key=row.key,
        value=row.value,
        scope=row.scope,
        approved=bool(row.approved),
        source=row.source,
        updated_at=row.updated_at,
    )


def _task(row: TaskRow) -> TaskRecord:
    return TaskRecord(
        id=row.id,
        project=row.project,
        title=row.title,
        description=row.description,
        status=row.status,
        detail=_load(row.detail, {}),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _skill(row: SkillUsageRow) -> SkillUsageRecord:
    return SkillUsageRecord(
        id=row.id,
        skill=row.skill,
        project=row.project,
        task_id=row.task_id,
        outcome=row.outcome,
        notes=row.notes,
        created_at=row.created_at,
    )


def _config(row: ConfigRow) -> ConfigRecord:
    return ConfigRecord(
        key=row.key, value=row.value, scope=row.scope, updated_at=row.updated_at
    )


def _entry(row: MemoryEntryRow) -> MemoryEntry:
    return MemoryEntry(
        id=row.id,
        project=row.project,
        kind=MemoryKind(row.kind),
        text=row.text,
        tags=_load(row.tags, []),
        source=row.source,
        importance=float(row.importance),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


@runtime_checkable
class MemoryStore(Protocol):
    """The persistence interface the memory engine depends on."""

    # conversations
    def add_turn(self, turn: ConversationTurn) -> ConversationTurn: ...
    def list_turns(
        self, *, project: str | None = None, session_id: str | None = None, limit: int = 50
    ) -> list[ConversationTurn]: ...
    def clear_turns(self, *, project: str | None = None, session_id: str | None = None) -> int: ...

    # projects
    def upsert_project(self, project: ProjectRecord) -> ProjectRecord: ...
    def get_project(self, name: str) -> ProjectRecord | None: ...
    def list_projects(self) -> list[ProjectRecord]: ...
    def delete_project(self, name: str) -> bool: ...

    # preferences
    def upsert_preference(self, preference: PreferenceRecord) -> PreferenceRecord: ...
    def get_preference(self, key: str) -> PreferenceRecord | None: ...
    def list_preferences(self) -> list[PreferenceRecord]: ...
    def delete_preference(self, key: str) -> bool: ...

    # tasks
    def upsert_task(self, task: TaskRecord) -> TaskRecord: ...
    def get_task(self, task_id: str) -> TaskRecord | None: ...
    def list_tasks(
        self, *, project: str | None = None, status: str | None = None, limit: int = 50
    ) -> list[TaskRecord]: ...
    def delete_task(self, task_id: str) -> bool: ...

    # skill usage
    def add_skill_usage(self, usage: SkillUsageRecord) -> SkillUsageRecord: ...
    def list_skill_usage(
        self, *, project: str | None = None, skill: str | None = None, limit: int = 50
    ) -> list[SkillUsageRecord]: ...

    # config
    def upsert_config(self, config: ConfigRecord) -> ConfigRecord: ...
    def get_config(self, key: str) -> ConfigRecord | None: ...
    def list_configs(self) -> list[ConfigRecord]: ...

    # free-form memory entries
    def add_entry(self, entry: MemoryEntry) -> MemoryEntry: ...
    def get_entry(self, memory_id: str) -> MemoryEntry | None: ...
    def update_entry(self, entry: MemoryEntry) -> MemoryEntry: ...
    def list_entries(
        self, *, project: str | None = None, kind: MemoryKind | None = None, limit: int = 500
    ) -> list[MemoryEntry]: ...
    def delete_entry(self, memory_id: str) -> bool: ...

    def counts(self) -> dict[str, int]: ...
    def close(self) -> None: ...


class SqliteStore:
    """SQLite-backed :class:`MemoryStore` (the production implementation)."""

    def __init__(self, db_path: Path | str, *, echo: bool = False) -> None:
        self.db_path = Path(db_path).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(
            f"sqlite:///{self.db_path.as_posix()}",
            echo=echo,
            future=True,
            connect_args={"check_same_thread": False},
        )
        event.listen(self.engine, "connect", self._set_pragmas)
        self._session_factory = sessionmaker(
            bind=self.engine, autoflush=False, expire_on_commit=False, future=True
        )
        MemoryBase.metadata.create_all(self.engine)

    @staticmethod
    def _set_pragmas(dbapi_connection, _record) -> None:  # type: ignore[no-untyped-def]
        apply_pragmas(dbapi_connection)

    def _session(self) -> Session:
        return self._session_factory()

    # -- conversations ----------------------------------------------------
    def add_turn(self, turn: ConversationTurn) -> ConversationTurn:
        if not turn.id:
            turn = turn.model_copy(update={"id": _new_id()})
        if not turn.created_at:
            turn = turn.model_copy(update={"created_at": _now()})
        with self._session() as session:
            session.add(
                ConversationRow(
                    id=turn.id,
                    project=turn.project,
                    session_id=turn.session_id,
                    role=turn.role.value,
                    content=turn.content,
                    created_at=turn.created_at,
                    meta=_dump(turn.metadata),
                )
            )
            session.commit()
        return turn

    def list_turns(
        self, *, project: str | None = None, session_id: str | None = None, limit: int = 50
    ) -> list[ConversationTurn]:
        statement = select(ConversationRow)
        if project is not None:
            statement = statement.where(ConversationRow.project == project)
        if session_id is not None:
            statement = statement.where(ConversationRow.session_id == session_id)
        statement = statement.order_by(ConversationRow.created_at.asc()).limit(max(1, limit))
        with self._session() as session:
            return [_turn(row) for row in session.execute(statement).scalars().all()]

    def clear_turns(self, *, project: str | None = None, session_id: str | None = None) -> int:
        with self._session() as session:
            rows = session.execute(select(ConversationRow)).scalars().all()
            removed = 0
            for row in rows:
                if project is not None and row.project != project:
                    continue
                if session_id is not None and row.session_id != session_id:
                    continue
                session.delete(row)
                removed += 1
            session.commit()
            return removed

    # -- projects ---------------------------------------------------------
    def upsert_project(self, project: ProjectRecord) -> ProjectRecord:
        now = _now()
        with self._session() as session:
            row = session.get(ProjectRow, project.name)
            if row is None:
                row = ProjectRow(name=project.name, created_at=now)
                session.add(row)
                created = now
            else:
                created = row.created_at
            row.title = project.title
            row.description = project.description
            row.status = project.status
            row.root_path = project.root_path
            row.tags = _dump(project.tags)
            row.updated_at = now
            session.commit()
        return project.model_copy(update={"created_at": created, "updated_at": now})

    def get_project(self, name: str) -> ProjectRecord | None:
        with self._session() as session:
            row = session.get(ProjectRow, name)
            return _project(row) if row is not None else None

    def list_projects(self) -> list[ProjectRecord]:
        with self._session() as session:
            rows = session.execute(
                select(ProjectRow).order_by(ProjectRow.updated_at.desc())
            ).scalars().all()
            return [_project(row) for row in rows]

    def delete_project(self, name: str) -> bool:
        with self._session() as session:
            row = session.get(ProjectRow, name)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True

    # -- preferences ------------------------------------------------------
    def upsert_preference(self, preference: PreferenceRecord) -> PreferenceRecord:
        now = _now()
        with self._session() as session:
            row = session.get(PreferenceRow, preference.key)
            if row is None:
                row = PreferenceRow(key=preference.key)
                session.add(row)
            row.value = preference.value
            row.scope = preference.scope
            row.approved = 1 if preference.approved else 0
            row.source = preference.source
            row.updated_at = now
            session.commit()
        return preference.model_copy(update={"updated_at": now})

    def get_preference(self, key: str) -> PreferenceRecord | None:
        with self._session() as session:
            row = session.get(PreferenceRow, key)
            return _preference(row) if row is not None else None

    def list_preferences(self) -> list[PreferenceRecord]:
        with self._session() as session:
            rows = session.execute(
                select(PreferenceRow).order_by(PreferenceRow.key.asc())
            ).scalars().all()
            return [_preference(row) for row in rows]

    def delete_preference(self, key: str) -> bool:
        with self._session() as session:
            row = session.get(PreferenceRow, key)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True

    # -- tasks ------------------------------------------------------------
    def upsert_task(self, task: TaskRecord) -> TaskRecord:
        now = _now()
        if not task.id:
            task = task.model_copy(update={"id": _new_id()})
        with self._session() as session:
            row = session.get(TaskRow, task.id)
            if row is None:
                row = TaskRow(id=task.id, created_at=now)
                session.add(row)
                created = now
            else:
                created = row.created_at
            row.project = task.project
            row.title = task.title
            row.description = task.description
            row.status = task.status
            row.detail = _dump(task.detail)
            row.updated_at = now
            session.commit()
        return task.model_copy(update={"created_at": created, "updated_at": now})

    def get_task(self, task_id: str) -> TaskRecord | None:
        with self._session() as session:
            row = session.get(TaskRow, task_id)
            return _task(row) if row is not None else None

    def list_tasks(
        self, *, project: str | None = None, status: str | None = None, limit: int = 50
    ) -> list[TaskRecord]:
        statement = select(TaskRow)
        if project is not None:
            statement = statement.where(TaskRow.project == project)
        if status is not None:
            statement = statement.where(TaskRow.status == status)
        statement = statement.order_by(TaskRow.updated_at.desc()).limit(max(1, limit))
        with self._session() as session:
            return [_task(row) for row in session.execute(statement).scalars().all()]

    def delete_task(self, task_id: str) -> bool:
        with self._session() as session:
            row = session.get(TaskRow, task_id)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True

    # -- skill usage ------------------------------------------------------
    def add_skill_usage(self, usage: SkillUsageRecord) -> SkillUsageRecord:
        if not usage.id:
            usage = usage.model_copy(update={"id": _new_id()})
        if not usage.created_at:
            usage = usage.model_copy(update={"created_at": _now()})
        with self._session() as session:
            session.add(
                SkillUsageRow(
                    id=usage.id,
                    skill=usage.skill,
                    project=usage.project,
                    task_id=usage.task_id,
                    outcome=usage.outcome,
                    notes=usage.notes,
                    created_at=usage.created_at,
                )
            )
            session.commit()
        return usage

    def list_skill_usage(
        self, *, project: str | None = None, skill: str | None = None, limit: int = 50
    ) -> list[SkillUsageRecord]:
        statement = select(SkillUsageRow)
        if project is not None:
            statement = statement.where(SkillUsageRow.project == project)
        if skill is not None:
            statement = statement.where(SkillUsageRow.skill == skill)
        statement = statement.order_by(SkillUsageRow.created_at.desc()).limit(max(1, limit))
        with self._session() as session:
            return [_skill(row) for row in session.execute(statement).scalars().all()]

    # -- config -----------------------------------------------------------
    def upsert_config(self, config: ConfigRecord) -> ConfigRecord:
        now = _now()
        with self._session() as session:
            row = session.get(ConfigRow, config.key)
            if row is None:
                row = ConfigRow(key=config.key)
                session.add(row)
            row.value = config.value
            row.scope = config.scope
            row.updated_at = now
            session.commit()
        return config.model_copy(update={"updated_at": now})

    def get_config(self, key: str) -> ConfigRecord | None:
        with self._session() as session:
            row = session.get(ConfigRow, key)
            return _config(row) if row is not None else None

    def list_configs(self) -> list[ConfigRecord]:
        with self._session() as session:
            rows = session.execute(
                select(ConfigRow).order_by(ConfigRow.key.asc())
            ).scalars().all()
            return [_config(row) for row in rows]

    # -- free-form memory entries ----------------------------------------
    def add_entry(self, entry: MemoryEntry) -> MemoryEntry:
        now = _now()
        if not entry.id:
            entry = entry.model_copy(update={"id": _new_id()})
        created = entry.created_at or now
        with self._session() as session:
            session.add(
                MemoryEntryRow(
                    id=entry.id,
                    project=entry.project,
                    kind=entry.kind.value,
                    text=entry.text,
                    tags=_dump(entry.tags),
                    source=entry.source,
                    importance=entry.importance,
                    created_at=created,
                    updated_at=now,
                )
            )
            session.commit()
        return entry.model_copy(update={"created_at": created, "updated_at": now})

    def get_entry(self, memory_id: str) -> MemoryEntry | None:
        with self._session() as session:
            row = session.get(MemoryEntryRow, memory_id)
            return _entry(row) if row is not None else None

    def update_entry(self, entry: MemoryEntry) -> MemoryEntry:
        now = _now()
        with self._session() as session:
            row = session.get(MemoryEntryRow, entry.id)
            if row is None:
                raise KeyError(entry.id)
            row.project = entry.project
            row.kind = entry.kind.value
            row.text = entry.text
            row.tags = _dump(entry.tags)
            row.source = entry.source
            row.importance = entry.importance
            row.updated_at = now
            created = row.created_at
            session.commit()
        return entry.model_copy(update={"created_at": created, "updated_at": now})

    def list_entries(
        self, *, project: str | None = None, kind: MemoryKind | None = None, limit: int = 500
    ) -> list[MemoryEntry]:
        statement = select(MemoryEntryRow)
        if project is not None:
            statement = statement.where(MemoryEntryRow.project == project)
        if kind is not None:
            statement = statement.where(MemoryEntryRow.kind == kind.value)
        statement = statement.order_by(MemoryEntryRow.updated_at.desc()).limit(max(1, limit))
        with self._session() as session:
            return [_entry(row) for row in session.execute(statement).scalars().all()]

    def delete_entry(self, memory_id: str) -> bool:
        with self._session() as session:
            row = session.get(MemoryEntryRow, memory_id)
            if row is None:
                return False
            session.delete(row)
            session.commit()
            return True

    # -- diagnostics ------------------------------------------------------
    def counts(self) -> dict[str, int]:
        tables = {
            "conversations": ConversationRow,
            "projects": ProjectRow,
            "preferences": PreferenceRow,
            "tasks": TaskRow,
            "skill_usage": SkillUsageRow,
            "config": ConfigRow,
            "entries": MemoryEntryRow,
        }
        with self._session() as session:
            return {
                name: int(session.execute(select(func.count()).select_from(model)).scalar_one())
                for name, model in tables.items()
            }

    def close(self) -> None:
        self.engine.dispose()
