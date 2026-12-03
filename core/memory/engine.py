"""The memory engine (Phase 10).

A façade over a :class:`~core.memory.store.MemoryStore` that turns raw storage
into the six memory categories from the roadmap plus free-form notes, and adds
relevance retrieval and project-context assembly. Tools reach it through
``context.metadata['runtime'].memory.engine``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .errors import MemoryNotFoundError, MemoryValidationError
from .retrieval import HashingEmbedder, select_relevant
from .schemas import (
    ConfigRecord,
    ConversationTurn,
    MemoryEntry,
    MemoryHit,
    MemoryKind,
    PreferenceRecord,
    ProjectContext,
    ProjectRecord,
    Role,
    SkillUsageRecord,
    TaskRecord,
)
from .store import MemoryStore


def _require(value: str, field_name: str) -> str:
    value = (value or "").strip()
    if not value:
        raise MemoryValidationError(f"'{field_name}' must not be empty.")
    return value


@dataclass
class MemoryEngine:
    """Read/write access to persistent project memory."""

    store: MemoryStore
    max_context: int = 8
    default_method: str = "keyword"
    _embedder: HashingEmbedder = field(default_factory=HashingEmbedder, repr=False)

    # -- diagnostics ------------------------------------------------------
    @property
    def available(self) -> bool:
        return self.store is not None

    def status(self) -> dict[str, object]:
        return {
            "available": self.available,
            "max_context": self.max_context,
            "default_method": self.default_method,
            "counts": self.store.counts() if self.store is not None else {},
        }

    # -- free-form memory -------------------------------------------------
    def remember(
        self,
        text: str,
        *,
        project: str = "",
        kind: MemoryKind | str = MemoryKind.NOTE,
        tags: list[str] | None = None,
        source: str = "",
        importance: float = 0.5,
    ) -> MemoryEntry:
        payload = _require(text, "text")
        entry = MemoryEntry(
            project=project,
            kind=MemoryKind(kind) if not isinstance(kind, MemoryKind) else kind,
            text=payload,
            tags=[str(t) for t in (tags or [])],
            source=source,
            importance=float(importance),
        )
        return self.store.add_entry(entry)

    def recall(
        self,
        query: str = "",
        *,
        project: str | None = None,
        kind: MemoryKind | str | None = None,
        limit: int = 8,
        min_score: float = 0.0,
        method: str | None = None,
    ) -> list[MemoryHit]:
        selected_kind = (
            MemoryKind(kind) if kind is not None and not isinstance(kind, MemoryKind) else kind
        )
        entries = self.store.list_entries(project=project or None, kind=selected_kind)
        return select_relevant(
            entries,
            query,
            limit=limit,
            min_score=min_score,
            method=method or self.default_method,
            embedder=self._embedder,
        )

    def update_memory(
        self,
        memory_id: str,
        *,
        text: str | None = None,
        tags: list[str] | None = None,
        importance: float | None = None,
        project: str | None = None,
    ) -> MemoryEntry:
        entry = self.store.get_entry(memory_id)
        if entry is None:
            raise MemoryNotFoundError(f"No memory entry with id '{memory_id}'.")
        updates: dict[str, object] = {}
        if text is not None:
            updates["text"] = _require(text, "text")
        if tags is not None:
            updates["tags"] = [str(t) for t in tags]
        if importance is not None:
            updates["importance"] = float(importance)
        if project is not None:
            updates["project"] = project
        return self.store.update_entry(entry.model_copy(update=updates))

    def forget(self, memory_id: str) -> bool:
        return self.store.delete_entry(memory_id)

    # -- project context --------------------------------------------------
    def build_context(
        self, query: str = "", *, project: str | None = None, limit: int | None = None
    ) -> ProjectContext:
        """Assemble the context needed to resume work on a project."""
        top = max(1, limit or self.max_context)
        record: ProjectRecord | None = None
        if project:
            record = self.store.get_project(project)
        memories = self.recall(query, project=project or None, limit=top)
        tasks = self.store.list_tasks(project=project or None, limit=top)
        preferences = [p for p in self.store.list_preferences() if p.approved]
        config = self.store.list_configs()
        conversation = self.store.list_turns(project=project or None, limit=top)
        context = ProjectContext(
            project=record,
            query=query,
            memories=memories,
            tasks=tasks,
            preferences=preferences,
            config=config,
            conversation=conversation,
        )
        context.text = self._render_context(context)
        return context

    @staticmethod
    def _render_context(context: ProjectContext) -> str:
        lines: list[str] = []
        if context.project is not None:
            project = context.project
            lines.append(f"Project: {project.title or project.name} [{project.status}]")
            if project.description:
                lines.append(project.description)
        if context.memories:
            lines.append("\nRelevant memory:")
            lines.extend(f"- {hit.entry.text}" for hit in context.memories)
        if context.tasks:
            lines.append("\nRecent tasks:")
            lines.extend(f"- [{task.status}] {task.title}" for task in context.tasks)
        if context.preferences:
            lines.append("\nPreferences:")
            lines.extend(f"- {p.key} = {p.value}" for p in context.preferences)
        if context.config:
            lines.append("\nConfiguration:")
            lines.extend(f"- {c.key} = {c.value}" for c in context.config)
        if context.conversation:
            lines.append("\nRecent conversation:")
            lines.extend(f"- {turn.role.value}: {turn.content}" for turn in context.conversation)
        return "\n".join(lines).strip()

    # -- projects ---------------------------------------------------------
    def upsert_project(
        self,
        name: str,
        *,
        title: str | None = None,
        description: str | None = None,
        status: str | None = None,
        root_path: str | None = None,
        tags: list[str] | None = None,
    ) -> ProjectRecord:
        name = _require(name, "name")
        existing = self.store.get_project(name)
        if existing is None:
            record = ProjectRecord(
                name=name,
                title=title or name,
                description=description or "",
                status=status or "active",
                root_path=root_path or "",
                tags=[str(t) for t in (tags or [])],
            )
        else:
            # Partial update: only fields the caller passed are overwritten.
            record = existing.model_copy(
                update={
                    "title": existing.title if title is None else title,
                    "description": (
                        existing.description if description is None else description
                    ),
                    "status": existing.status if status is None else status,
                    "root_path": existing.root_path if root_path is None else root_path,
                    "tags": existing.tags if tags is None else [str(t) for t in tags],
                }
            )
        return self.store.upsert_project(record)

    def get_project(self, name: str) -> ProjectRecord | None:
        return self.store.get_project(name)

    def list_projects(self) -> list[ProjectRecord]:
        return self.store.list_projects()

    def delete_project(self, name: str) -> bool:
        return self.store.delete_project(name)

    # -- preferences ------------------------------------------------------
    def set_preference(
        self,
        key: str,
        value: str,
        *,
        scope: str = "global",
        approved: bool = True,
        source: str = "",
    ) -> PreferenceRecord:
        record = PreferenceRecord(
            key=_require(key, "key"),
            value=str(value),
            scope=scope,
            approved=approved,
            source=source,
        )
        return self.store.upsert_preference(record)

    def get_preference(self, key: str) -> PreferenceRecord | None:
        return self.store.get_preference(key)

    def list_preferences(self) -> list[PreferenceRecord]:
        return self.store.list_preferences()

    def delete_preference(self, key: str) -> bool:
        return self.store.delete_preference(key)

    # -- technical config -------------------------------------------------
    def set_config(self, key: str, value: str, *, scope: str = "global") -> ConfigRecord:
        return self.store.upsert_config(
            ConfigRecord(key=_require(key, "key"), value=str(value), scope=scope)
        )

    def get_config(self, key: str) -> ConfigRecord | None:
        return self.store.get_config(key)

    def list_configs(self) -> list[ConfigRecord]:
        return self.store.list_configs()

    # -- tasks ------------------------------------------------------------
    def record_task(
        self,
        title: str,
        *,
        project: str = "",
        description: str = "",
        status: str = "queued",
        detail: dict | None = None,
    ) -> TaskRecord:
        return self.store.upsert_task(
            TaskRecord(
                project=project,
                title=_require(title, "title"),
                description=description,
                status=status,
                detail=detail or {},
            )
        )

    def update_task(
        self,
        task_id: str,
        *,
        status: str | None = None,
        detail: dict | None = None,
        description: str | None = None,
    ) -> TaskRecord:
        task = self.store.get_task(task_id)
        if task is None:
            raise MemoryNotFoundError(f"No task with id '{task_id}'.")
        updates: dict[str, object] = {}
        if status is not None:
            updates["status"] = status
        if detail is not None:
            updates["detail"] = detail
        if description is not None:
            updates["description"] = description
        return self.store.upsert_task(task.model_copy(update=updates))

    def get_task(self, task_id: str) -> TaskRecord | None:
        return self.store.get_task(task_id)

    def list_tasks(
        self, *, project: str | None = None, status: str | None = None, limit: int = 50
    ) -> list[TaskRecord]:
        return self.store.list_tasks(project=project or None, status=status, limit=limit)

    def delete_task(self, task_id: str) -> bool:
        return self.store.delete_task(task_id)

    # -- skill usage ------------------------------------------------------
    def record_skill_usage(
        self,
        skill: str,
        *,
        project: str = "",
        task_id: str = "",
        outcome: str = "success",
        notes: str = "",
    ) -> SkillUsageRecord:
        return self.store.add_skill_usage(
            SkillUsageRecord(
                skill=_require(skill, "skill"),
                project=project,
                task_id=task_id,
                outcome=outcome,
                notes=notes,
            )
        )

    def list_skill_usage(
        self, *, project: str | None = None, skill: str | None = None, limit: int = 50
    ) -> list[SkillUsageRecord]:
        return self.store.list_skill_usage(project=project or None, skill=skill, limit=limit)

    # -- conversation -----------------------------------------------------
    def record_turn(
        self,
        content: str,
        *,
        role: Role | str = Role.USER,
        project: str = "",
        session_id: str = "",
        metadata: dict | None = None,
    ) -> ConversationTurn:
        turn = ConversationTurn(
            project=project,
            session_id=session_id,
            role=Role(role) if not isinstance(role, Role) else role,
            content=_require(content, "content"),
            metadata=metadata or {},
        )
        return self.store.add_turn(turn)

    def get_conversation(
        self, *, project: str | None = None, session_id: str | None = None, limit: int = 50
    ) -> list[ConversationTurn]:
        return self.store.list_turns(
            project=project or None, session_id=session_id, limit=limit
        )

    def clear_conversation(
        self, *, project: str | None = None, session_id: str | None = None
    ) -> int:
        return self.store.clear_turns(project=project or None, session_id=session_id)
