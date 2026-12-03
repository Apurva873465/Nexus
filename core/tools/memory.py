"""Memory & project-intelligence tools (Phase 10).

These tools expose the Phase 10 memory studio to the agent and the API. Every
call goes through the same Phase 5 :class:`~core.execution.runner.ToolRunner`
pipeline (validate -> risk -> policy -> approval -> execute -> audit).

Recall, listing and context assembly are SAFE; anything that writes, updates or
deletes memory is MODERATE. The store is workspace-local (``database/memory.sqlite3``),
so nothing leaves the machine.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..permissions.base import PermissionLevel
from .base import Tool, ToolContext, ToolResult
from .errors import ToolExecutionError, ToolValidationError

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ..memory.studio import MemoryStudio


def _studio(context: ToolContext) -> "MemoryStudio":
    runtime = context.metadata.get("runtime")
    studio = getattr(runtime, "memory", None) if runtime is not None else None
    if studio is None:
        raise ToolExecutionError("The memory studio is not available for this run.")
    return studio


def _engine(context: ToolContext):
    return _studio(context).engine


def _kind(value: str | None):
    from ..memory.schemas import MemoryKind

    if not value:
        return None
    try:
        return MemoryKind(str(value).strip().lower())
    except ValueError as exc:
        allowed = ", ".join(k.value for k in MemoryKind)
        raise ToolValidationError(f"Unknown memory kind '{value}'. Allowed: {allowed}") from exc


def _tags(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [t.strip() for t in value.split(",") if t.strip()]
    if isinstance(value, (list, tuple)):
        return [str(t) for t in value]
    raise ToolValidationError("'tags' must be a list of strings or a comma-separated string.")


class _MemoryTool(Tool):
    """Shared base for memory tools."""

    category = "memory"
    run_timeout = 60.0


# --------------------------------------------------------------------------
# read-only (SAFE)
# --------------------------------------------------------------------------
class MemoryStatusTool(_MemoryTool):
    name = "memory_status"
    description = "Report memory diagnostics: available store, counts per category."
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        status = studio.status()
        counts = status["engine"]["counts"]
        summary = ", ".join(f"{name}={count}" for name, count in counts.items())
        return ToolResult.success(
            f"Memory store at {status['db_path']} ({summary}).", data=status
        )


class ListProjectsTool(_MemoryTool):
    name = "list_projects"
    description = "List the projects Nexus has stored, most recently updated first."
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        projects = _engine(context).list_projects()
        if not projects:
            return ToolResult.success("No projects stored yet.", data=[])
        return ToolResult.success(
            f"{len(projects)} project(s): "
            + ", ".join(p.name for p in projects),
            data=[p.model_dump(mode="json") for p in projects],
        )


class GetProjectTool(_MemoryTool):
    name = "get_project"
    description = "Fetch a single stored project's metadata by name."
    parameters = {
        "type": "object",
        "properties": {"name": {"type": "string", "description": "Project name."}},
        "required": ["name"],
        "additionalProperties": False,
    }

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        project = _engine(context).get_project(str(arguments["name"]).strip())
        if project is None:
            return ToolResult.success(
                f"No project named '{arguments['name']}'.", data={"found": False}
            )
        return ToolResult.success(
            f"{project.name}: {project.title} [{project.status}]",
            data={"found": True, "project": project.model_dump(mode="json")},
        )


class RecallMemoryTool(_MemoryTool):
    name = "recall_memory"
    description = (
        "Search stored memory entries for the most relevant matches to a query "
        "(keyword or vector scoring)."
    )
    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "What to recall."},
            "project": {"type": "string", "description": "Limit to one project."},
            "kind": {"type": "string", "description": "Limit to a memory kind."},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50, "default": 8},
            "min_score": {"type": "number", "minimum": 0, "default": 0},
            "method": {"type": "string", "enum": ["keyword", "vector"], "default": "keyword"},
        },
        "additionalProperties": False,
    }

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        hits = _engine(context).recall(
            str(arguments.get("query", "")),
            project=arguments.get("project"),
            kind=_kind(arguments.get("kind")),
            limit=int(arguments.get("limit", 8)),
            min_score=float(arguments.get("min_score", 0.0)),
            method=arguments.get("method"),
        )
        if not hits:
            return ToolResult.success("No matching memory found.", data=[])
        lines = [f"{round(h.score, 3)}  [{h.entry.kind.value}] {h.entry.text}" for h in hits]
        return ToolResult.success(
            f"{len(hits)} match(es):\n" + "\n".join(lines),
            data=[h.model_dump(mode="json") for h in hits],
        )


class BuildProjectContextTool(_MemoryTool):
    name = "build_project_context"
    description = (
        "Assemble the context needed to resume a project: its metadata, the most "
        "relevant memories, recent tasks, approved preferences, config and recent "
        "conversation."
    )
    parameters = {
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Focus of the current work."},
            "project": {"type": "string", "description": "Project to resume."},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50},
        },
        "additionalProperties": False,
    }

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        context_obj = _engine(context).build_context(
            str(arguments.get("query", "")),
            project=arguments.get("project"),
            limit=arguments.get("limit"),
        )
        text = context_obj.text or "No stored context for this query yet."
        return ToolResult.success(text, data=context_obj.model_dump(mode="json"))


class ListPreferencesTool(_MemoryTool):
    name = "list_preferences"
    description = "List the user preferences Nexus has remembered."
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        prefs = _engine(context).list_preferences()
        if not prefs:
            return ToolResult.success("No preferences stored.", data=[])
        lines = [f"{p.key} = {p.value}{' (approved)' if p.approved else ''}" for p in prefs]
        return ToolResult.success(
            f"{len(prefs)} preference(s):\n" + "\n".join(lines),
            data=[p.model_dump(mode="json") for p in prefs],
        )


class ListTasksTool(_MemoryTool):
    name = "list_tasks"
    description = "List stored task history, optionally filtered by project or status."
    parameters = {
        "type": "object",
        "properties": {
            "project": {"type": "string"},
            "status": {"type": "string"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
        },
        "additionalProperties": False,
    }

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        tasks = _engine(context).list_tasks(
            project=arguments.get("project"),
            status=arguments.get("status"),
            limit=int(arguments.get("limit", 50)),
        )
        if not tasks:
            return ToolResult.success("No tasks stored.", data=[])
        lines = [f"[{t.status}] {t.title} ({t.id})" for t in tasks]
        return ToolResult.success(
            f"{len(tasks)} task(s):\n" + "\n".join(lines),
            data=[t.model_dump(mode="json") for t in tasks],
        )


class ListSkillUsageTool(_MemoryTool):
    name = "list_skill_usage"
    description = "List recorded skill usage, optionally filtered by project or skill."
    parameters = {
        "type": "object",
        "properties": {
            "project": {"type": "string"},
            "skill": {"type": "string"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
        },
        "additionalProperties": False,
    }

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        usage = _engine(context).list_skill_usage(
            project=arguments.get("project"),
            skill=arguments.get("skill"),
            limit=int(arguments.get("limit", 50)),
        )
        if not usage:
            return ToolResult.success("No skill usage recorded.", data=[])
        lines = [f"[{u.outcome}] {u.skill} ({u.created_at})" for u in usage]
        return ToolResult.success(
            f"{len(usage)} record(s):\n" + "\n".join(lines),
            data=[u.model_dump(mode="json") for u in usage],
        )


class ListConfigTool(_MemoryTool):
    name = "list_config"
    description = "List remembered technical configuration values."
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        configs = _engine(context).list_configs()
        if not configs:
            return ToolResult.success("No configuration stored.", data=[])
        lines = [f"{c.key} = {c.value}" for c in configs]
        return ToolResult.success(
            f"{len(configs)} config value(s):\n" + "\n".join(lines),
            data=[c.model_dump(mode="json") for c in configs],
        )


class GetConversationTool(_MemoryTool):
    name = "get_conversation"
    description = "Retrieve stored conversation turns, optionally for a project or session."
    parameters = {
        "type": "object",
        "properties": {
            "project": {"type": "string"},
            "session_id": {"type": "string"},
            "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
        },
        "additionalProperties": False,
    }

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        turns = _engine(context).get_conversation(
            project=arguments.get("project"),
            session_id=arguments.get("session_id"),
            limit=int(arguments.get("limit", 50)),
        )
        if not turns:
            return ToolResult.success("No conversation stored.", data=[])
        lines = [f"{t.role.value}: {t.content}" for t in turns]
        return ToolResult.success(
            f"{len(turns)} turn(s):\n" + "\n".join(lines),
            data=[t.model_dump(mode="json") for t in turns],
        )


# --------------------------------------------------------------------------
# writes (MODERATE)
# --------------------------------------------------------------------------
class RememberTool(_MemoryTool):
    name = "remember"
    description = "Store a free-form memory entry (a fact, note or decision)."
    parameters = {
        "type": "object",
        "properties": {
            "text": {"type": "string", "description": "The memory to store."},
            "project": {"type": "string"},
            "kind": {"type": "string", "description": "Memory kind (default: note)."},
            "tags": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Optional labels.",
            },
            "source": {"type": "string"},
            "importance": {"type": "number", "minimum": 0, "maximum": 1, "default": 0.5},
        },
        "required": ["text"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        entry = _engine(context).remember(
            str(arguments["text"]),
            project=str(arguments.get("project", "")),
            kind=_kind(arguments.get("kind")) or "note",
            tags=_tags(arguments.get("tags")),
            source=str(arguments.get("source", "")),
            importance=float(arguments.get("importance", 0.5)),
        )
        return ToolResult.success(
            f"Remembered ({entry.kind.value}) as {entry.id}.", data=entry.model_dump(mode="json")
        )


class UpdateMemoryTool(_MemoryTool):
    name = "update_memory"
    description = "Update an existing memory entry's text, tags, projection or importance."
    parameters = {
        "type": "object",
        "properties": {
            "id": {"type": "string", "description": "Memory entry id."},
            "text": {"type": "string"},
            "tags": {"type": "array", "items": {"type": "string"}},
            "importance": {"type": "number", "minimum": 0, "maximum": 1},
            "project": {"type": "string"},
        },
        "required": ["id"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        entry = _engine(context).update_memory(
            str(arguments["id"]),
            text=arguments.get("text"),
            tags=_tags(arguments["tags"]) if arguments.get("tags") is not None else None,
            importance=arguments.get("importance"),
            project=arguments.get("project"),
        )
        return ToolResult.success(
            f"Updated memory {entry.id}.", data=entry.model_dump(mode="json")
        )


class ForgetMemoryTool(_MemoryTool):
    name = "forget_memory"
    description = "Delete a stored memory entry by id."
    parameters = {
        "type": "object",
        "properties": {"id": {"type": "string", "description": "Memory entry id."}},
        "required": ["id"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        memory_id = str(arguments["id"])
        if not _engine(context).forget(memory_id):
            raise ToolExecutionError(f"No memory entry with id '{memory_id}'.")
        return ToolResult.success(f"Forgot memory {memory_id}.", data={"deleted": memory_id})


class UpsertProjectTool(_MemoryTool):
    name = "upsert_project"
    description = "Create or update a stored project's metadata."
    parameters = {
        "type": "object",
        "properties": {
            "name": {"type": "string", "description": "Stable project name (id)."},
            "title": {"type": "string"},
            "description": {"type": "string"},
            "status": {"type": "string", "description": "e.g. active | paused | done."},
            "root_path": {"type": "string"},
            "tags": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["name"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        title = arguments.get("title")
        description = arguments.get("description")
        status = arguments.get("status")
        root_path = arguments.get("root_path")
        tags = arguments.get("tags")
        project = _engine(context).upsert_project(
            str(arguments["name"]),
            title=None if title is None else str(title),
            description=None if description is None else str(description),
            status=None if status is None else str(status),
            root_path=None if root_path is None else str(root_path),
            tags=None if tags is None else _tags(tags),
        )
        return ToolResult.success(
            f"Stored project '{project.name}'.", data=project.model_dump(mode="json")
        )


class DeleteProjectTool(_MemoryTool):
    name = "delete_project"
    description = "Delete a stored project by name."
    parameters = {
        "type": "object",
        "properties": {"name": {"type": "string"}},
        "required": ["name"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        name = str(arguments["name"])
        if not _engine(context).delete_project(name):
            raise ToolExecutionError(f"No project named '{name}'.")
        return ToolResult.success(f"Deleted project '{name}'.", data={"deleted": name})


class SetPreferenceTool(_MemoryTool):
    name = "set_preference"
    description = "Store a user-approved preference (a durable 'how I like things' value)."
    parameters = {
        "type": "object",
        "properties": {
            "key": {"type": "string"},
            "value": {"type": "string"},
            "scope": {"type": "string", "default": "global"},
            "approved": {"type": "boolean", "default": True},
            "source": {"type": "string"},
        },
        "required": ["key", "value"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        preference = _engine(context).set_preference(
            str(arguments["key"]),
            str(arguments["value"]),
            scope=str(arguments.get("scope", "global")),
            approved=bool(arguments.get("approved", True)),
            source=str(arguments.get("source", "")),
        )
        return ToolResult.success(
            f"Preference '{preference.key}' = {preference.value}.",
            data=preference.model_dump(mode="json"),
        )


class SetConfigTool(_MemoryTool):
    name = "set_config"
    description = "Remember a technical configuration value across runs."
    parameters = {
        "type": "object",
        "properties": {
            "key": {"type": "string"},
            "value": {"type": "string"},
            "scope": {"type": "string", "default": "global"},
        },
        "required": ["key", "value"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        config = _engine(context).set_config(
            str(arguments["key"]),
            str(arguments["value"]),
            scope=str(arguments.get("scope", "global")),
        )
        return ToolResult.success(
            f"Config '{config.key}' = {config.value}.", data=config.model_dump(mode="json")
        )


class RecordTaskTool(_MemoryTool):
    name = "record_task"
    description = "Record a task in project history."
    parameters = {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "project": {"type": "string"},
            "description": {"type": "string"},
            "status": {"type": "string", "default": "queued"},
            "detail": {"type": "object"},
        },
        "required": ["title"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        task = _engine(context).record_task(
            str(arguments["title"]),
            project=str(arguments.get("project", "")),
            description=str(arguments.get("description", "")),
            status=str(arguments.get("status", "queued")),
            detail=arguments.get("detail") or {},
        )
        return ToolResult.success(
            f"Task '{task.title}' [{task.status}] recorded as {task.id}.",
            data=task.model_dump(mode="json"),
        )


class RecordSkillUsageTool(_MemoryTool):
    name = "record_skill_usage"
    description = "Record that a skill was used (and how it went)."
    parameters = {
        "type": "object",
        "properties": {
            "skill": {"type": "string"},
            "project": {"type": "string"},
            "task_id": {"type": "string"},
            "outcome": {"type": "string", "default": "success"},
            "notes": {"type": "string"},
        },
        "required": ["skill"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        usage = _engine(context).record_skill_usage(
            str(arguments["skill"]),
            project=str(arguments.get("project", "")),
            task_id=str(arguments.get("task_id", "")),
            outcome=str(arguments.get("outcome", "success")),
            notes=str(arguments.get("notes", "")),
        )
        return ToolResult.success(
            f"Recorded skill '{usage.skill}' usage ({usage.outcome}).",
            data=usage.model_dump(mode="json"),
        )


class RecordConversationTurnTool(_MemoryTool):
    name = "record_conversation_turn"
    description = "Store one conversation turn (user/assistant/system/tool) in memory."
    parameters = {
        "type": "object",
        "properties": {
            "content": {"type": "string"},
            "role": {"type": "string", "enum": ["user", "assistant", "system", "tool"]},
            "project": {"type": "string"},
            "session_id": {"type": "string"},
        },
        "required": ["content"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        turn = _engine(context).record_turn(
            str(arguments["content"]),
            role=str(arguments.get("role", "user")),
            project=str(arguments.get("project", "")),
            session_id=str(arguments.get("session_id", "")),
        )
        return ToolResult.success(
            f"Stored conversation turn {turn.id} ({turn.role.value}).",
            data=turn.model_dump(mode="json"),
        )


MEMORY_TOOLS: tuple[type[_MemoryTool], ...] = (
    # read-only (SAFE)
    MemoryStatusTool,
    ListProjectsTool,
    GetProjectTool,
    RecallMemoryTool,
    BuildProjectContextTool,
    ListPreferencesTool,
    ListTasksTool,
    ListSkillUsageTool,
    ListConfigTool,
    GetConversationTool,
    # writes (MODERATE)
    RememberTool,
    UpdateMemoryTool,
    ForgetMemoryTool,
    UpsertProjectTool,
    DeleteProjectTool,
    SetPreferenceTool,
    SetConfigTool,
    RecordTaskTool,
    RecordSkillUsageTool,
    RecordConversationTurnTool,
)
