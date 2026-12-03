"""Advanced autonomous-agent tools (Phase 13).

These tools expose the Phase 13 autonomy studio to the agent and the API:
multi-agent coordination, reusable workflow pipelines, background jobs,
scheduled workflows, automatic error diagnosis, the skill marketplace and the
optional plugin/remote surfaces.

Every call goes through the same Phase 5
:class:`~core.execution.runner.ToolRunner` pipeline (validate -> risk -> policy
-> approval -> execute -> audit). Read-only introspection is SAFE; anything that
runs agents/workflows, schedules work or installs code is MODERATE or HIGH (so it
requires approval under the default ``guard`` policy).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..permissions.base import PermissionLevel
from .base import Tool, ToolContext, ToolResult
from .errors import ToolExecutionError, ToolValidationError

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ..autonomy.studio import AutonomyStudio


def _studio(context: ToolContext) -> "AutonomyStudio":
    runtime = context.metadata.get("runtime")
    studio = getattr(runtime, "autonomy", None) if runtime is not None else None
    if studio is None:
        raise ToolExecutionError("The autonomy studio is not available for this run.")
    return studio


def _marketplace(context: ToolContext):
    studio = _studio(context)
    if studio.marketplace is None:
        raise ToolExecutionError("The skill marketplace is not available.")
    return studio.marketplace


class _AutonomyTool(Tool):
    """Shared base for autonomy tools."""

    category = "autonomy"
    run_timeout = 120.0


# --------------------------------------------------------------------------
# introspection (SAFE)
# --------------------------------------------------------------------------
class AutonomyStatusTool(_AutonomyTool):
    name = "autonomy_status"
    description = (
        "Report the advanced autonomous-agent subsystem: specialist roles, "
        "workflow templates, bus messages, background jobs and schedules."
    )
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        status = _studio(context).status()
        return ToolResult.success(
            f"{len(status['specialists'])} specialist(s), "
            f"{len(status['workflows'])} workflow(s), "
            f"{status['active_jobs']} active job(s), "
            f"{status['schedules']} schedule(s).",
            data=status,
        )


class ListSpecialistsTool(_AutonomyTool):
    name = "list_specialists"
    description = "List the specialist agent roles Nexus can coordinate."
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        specs = _studio(context).specialists.list()
        lines = [f"{s.role.value}: {s.name} — {s.description}" for s in specs]
        return ToolResult.success(
            f"{len(specs)} specialist(s):\n" + "\n".join(lines),
            data=[
                {"role": s.role.value, "name": s.name, "description": s.description}
                for s in specs
            ],
        )


class PlanDelegationsTool(_AutonomyTool):
    name = "plan_delegations"
    description = (
        "Decompose a request into role-specific specialist delegations without "
        "running them (heuristic planning preview)."
    )
    parameters = {
        "type": "object",
        "properties": {"message": {"type": "string"}},
        "required": ["message"],
        "additionalProperties": False,
    }

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        plan = _studio(context).plan(str(arguments["message"]))
        if not plan:
            return ToolResult.success("No delegations derived from the request.", data=[])
        lines = [f"{i}. [{d['role']}] {d['instruction']}" for i, d in enumerate(plan, 1)]
        return ToolResult.success(
            f"{len(plan)} delegation(s):\n" + "\n".join(lines), data=plan
        )


class ListWorkflowsTool(_AutonomyTool):
    name = "list_workflows"
    description = "List the reusable workflow (task pipeline) templates."
    parameters = {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "Optional search term."}},
        "additionalProperties": False,
    }

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        library = _studio(context).library
        query = str(arguments.get("query", "") or "")
        workflows = library.search(query) if query else library.list()
        lines = [f"{w.id}: {w.name} ({len(w.steps)} step(s)) — {w.description}" for w in workflows]
        return ToolResult.success(
            f"{len(workflows)} workflow(s):\n" + "\n".join(lines),
            data=[w.model_dump(mode="json") for w in workflows],
        )


class ListJobsTool(_AutonomyTool):
    name = "list_jobs"
    description = "List background jobs (long-running tasks), newest first."
    parameters = {
        "type": "object",
        "properties": {
            "status": {"type": "string", "description": "Filter by status."},
            "limit": {"type": "integer", "minimum": 1, "maximum": 200, "default": 50},
        },
        "additionalProperties": False,
    }

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        jobs = _studio(context).jobs.list()
        status_filter = arguments.get("status")
        if status_filter:
            wanted = str(status_filter).strip().lower()
            jobs = [j for j in jobs if j.status.value == wanted]
        limit = int(arguments.get("limit", 50))
        jobs = jobs[:limit]
        if not jobs:
            return ToolResult.success("No jobs.", data=[])
        lines = [f"{j.id} [{j.status.value}] {j.kind}: {j.label}" for j in jobs]
        return ToolResult.success(
            f"{len(jobs)} job(s):\n" + "\n".join(lines),
            data=[j.model_dump(mode="json") for j in jobs],
        )


class GetJobTool(_AutonomyTool):
    name = "get_job"
    description = "Fetch a single background job's record by id."
    parameters = {
        "type": "object",
        "properties": {"id": {"type": "string"}},
        "required": ["id"],
        "additionalProperties": False,
    }

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        job = _studio(context).jobs.get(str(arguments["id"]))
        if job is None:
            return ToolResult.success(
                f"No job with id '{arguments['id']}'.", data={"found": False}
            )
        return ToolResult.success(
            f"Job {job.id} [{job.status.value}] {job.kind}: {job.label}",
            data={"found": True, "job": job.model_dump(mode="json")},
        )


class ListSchedulesTool(_AutonomyTool):
    name = "list_schedules"
    description = "List the recurring workflow schedules."
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        entries = _studio(context).scheduler.list()
        if not entries:
            return ToolResult.success("No schedules.", data=[])
        lines = [
            f"{e.id} {'on' if e.enabled else 'off'} every {e.interval_seconds:g}s -> "
            f"{e.workflow_id} ({e.runs} run(s))"
            for e in entries
        ]
        return ToolResult.success(
            f"{len(entries)} schedule(s):\n" + "\n".join(lines),
            data=[e.model_dump(mode="json") for e in entries],
        )


class DiagnoseErrorTool(_AutonomyTool):
    name = "diagnose_error"
    description = (
        "Automatically diagnose an error or failure output and suggest a fix "
        "(deterministic, no model call)."
    )
    parameters = {
        "type": "object",
        "properties": {
            "error": {"type": "string", "description": "The error text or traceback."},
            "context": {"type": "string", "description": "Optional context."},
        },
        "required": ["error"],
        "additionalProperties": False,
    }

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        diagnosis = _studio(context).diagnoser.diagnose(
            str(arguments["error"]), context=str(arguments.get("context", ""))
        )
        return ToolResult.success(
            f"[{diagnosis.category}] {diagnosis.summary} "
            f"Cause: {diagnosis.likely_cause} Fix: {diagnosis.suggested_fix}",
            data=diagnosis.model_dump(mode="json"),
        )


class MarketplaceListTool(_AutonomyTool):
    name = "marketplace_list"
    description = "List skills available in the local marketplace catalog."
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        entries = _marketplace(context).catalog()
        if not entries:
            return ToolResult.success("The marketplace catalog is empty.", data=[])
        lines = [
            f"{e.id} v{e.version or '?'} {'(installed)' if e.installed else ''} — {e.description}"
            for e in entries
        ]
        return ToolResult.success(
            f"{len(entries)} catalog skill(s):\n" + "\n".join(lines),
            data=[e.model_dump(mode="json") for e in entries],
        )


class MarketplaceSearchTool(_AutonomyTool):
    name = "marketplace_search"
    description = "Search the marketplace catalog by id/name/description."
    parameters = {
        "type": "object",
        "properties": {"query": {"type": "string"}},
        "required": ["query"],
        "additionalProperties": False,
    }

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        entries = _marketplace(context).search(str(arguments["query"]))
        if not entries:
            return ToolResult.success("No matching skills.", data=[])
        lines = [f"{e.id}: {e.description}" for e in entries]
        return ToolResult.success(
            f"{len(entries)} match(es):\n" + "\n".join(lines),
            data=[e.model_dump(mode="json") for e in entries],
        )


class ListPluginsTool(_AutonomyTool):
    name = "list_plugins"
    description = "List plugins discovered on disk (does not load or execute them)."
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        plugins = _studio(context).plugins
        if plugins is None:
            return ToolResult.success("No plugin directory configured.", data=[])
        infos = plugins.discover()
        if not infos:
            return ToolResult.success("No plugins discovered.", data=[])
        lines = [f"{i.name} ({'code-loading enabled' if plugins.allow_code else 'load disabled'})" for i in infos]
        return ToolResult.success(
            f"{len(infos)} plugin(s):\n" + "\n".join(lines),
            data=[i.model_dump(mode="json") for i in infos],
        )


class RemoteStatusTool(_AutonomyTool):
    name = "remote_status"
    description = "Report the optional remote-access configuration and status."
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        status = _studio(context).remote.status()
        return ToolResult.success(status.note, data=status.model_dump(mode="json"))


# --------------------------------------------------------------------------
# actions (MODERATE)
# --------------------------------------------------------------------------
class CoordinateAgentsTool(_AutonomyTool):
    name = "coordinate_agents"
    description = (
        "Coordinate specialist agents (research/coding/media/general) to complete "
        "a multi-part request, sharing findings and verifying the result."
    )
    parameters = {
        "type": "object",
        "properties": {
            "message": {"type": "string", "description": "The request to coordinate."},
            "goal": {"type": "string", "description": "Optional explicit goal."},
        },
        "required": ["message"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    run_timeout = 900.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        result = await _studio(context).coordinate(
            str(arguments["message"]), goal=arguments.get("goal")
        )
        return ToolResult.success(
            f"Coordination {result.status}: {result.output or '(no output)'}",
            data=result.model_dump(mode="json"),
        )


class RunWorkflowTool(_AutonomyTool):
    name = "run_workflow"
    description = "Run a reusable workflow (task pipeline) template to completion."
    parameters = {
        "type": "object",
        "properties": {"workflow_id": {"type": "string"}},
        "required": ["workflow_id"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    run_timeout = 900.0

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        run = await _studio(context).run_workflow(str(arguments["workflow_id"]))
        return ToolResult.success(
            f"Workflow {run['workflow_id']} {run['status']}.",
            data=run,
        )


class SubmitCoordinationTool(_AutonomyTool):
    name = "submit_coordination"
    description = "Submit a multi-agent coordination run as a background job."
    parameters = {
        "type": "object",
        "properties": {
            "message": {"type": "string"},
            "goal": {"type": "string"},
        },
        "required": ["message"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        job = _studio(context).submit_coordination(
            str(arguments["message"]), goal=arguments.get("goal")
        )
        return ToolResult.success(
            f"Submitted coordination job {job.id}.", data=job.model_dump(mode="json")
        )


class SubmitWorkflowTool(_AutonomyTool):
    name = "submit_workflow"
    description = "Submit a workflow run as a background job."
    parameters = {
        "type": "object",
        "properties": {
            "workflow_id": {"type": "string"},
            "label": {"type": "string"},
        },
        "required": ["workflow_id"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        job = _studio(context).submit_workflow(
            str(arguments["workflow_id"]), label=str(arguments.get("label", ""))
        )
        return ToolResult.success(
            f"Submitted workflow job {job.id}.", data=job.model_dump(mode="json")
        )


class CancelJobTool(_AutonomyTool):
    name = "cancel_job"
    description = "Cancel a running background job by id."
    parameters = {
        "type": "object",
        "properties": {"id": {"type": "string"}},
        "required": ["id"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        job_id = str(arguments["id"])
        if not _studio(context).jobs.cancel(job_id):
            raise ToolExecutionError(f"Job '{job_id}' is not running or does not exist.")
        return ToolResult.success(f"Cancelled job {job_id}.", data={"cancelled": job_id})


class DeleteJobTool(_AutonomyTool):
    name = "delete_job"
    description = "Delete a finished background job's record by id."
    parameters = {
        "type": "object",
        "properties": {"id": {"type": "string"}},
        "required": ["id"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        job_id = str(arguments["id"])
        if not _studio(context).jobs.delete(job_id):
            raise ToolExecutionError(f"Job '{job_id}' could not be deleted (still running or unknown).")
        return ToolResult.success(f"Deleted job {job_id}.", data={"deleted": job_id})


class ScheduleWorkflowTool(_AutonomyTool):
    name = "schedule_workflow"
    description = "Schedule a workflow to run repeatedly on an interval (seconds)."
    parameters = {
        "type": "object",
        "properties": {
            "workflow_id": {"type": "string"},
            "interval_seconds": {"type": "number", "minimum": 1},
            "label": {"type": "string"},
            "first_delay_seconds": {"type": "number", "minimum": 0},
        },
        "required": ["workflow_id", "interval_seconds"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        entry = _studio(context).scheduler.add(
            str(arguments["workflow_id"]),
            float(arguments["interval_seconds"]),
            label=str(arguments.get("label", "")),
            first_delay_seconds=arguments.get("first_delay_seconds"),
        )
        return ToolResult.success(
            f"Scheduled '{entry.workflow_id}' every {entry.interval_seconds:g}s as {entry.id}.",
            data=entry.model_dump(mode="json"),
        )


class UnscheduleWorkflowTool(_AutonomyTool):
    name = "unschedule_workflow"
    description = "Remove a recurring workflow schedule by id."
    parameters = {
        "type": "object",
        "properties": {"id": {"type": "string"}},
        "required": ["id"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        schedule_id = str(arguments["id"])
        if not _studio(context).scheduler.remove(schedule_id):
            raise ToolExecutionError(f"No schedule with id '{schedule_id}'.")
        return ToolResult.success(
            f"Removed schedule {schedule_id}.", data={"removed": schedule_id}
        )


class SetScheduleEnabledTool(_AutonomyTool):
    name = "set_schedule_enabled"
    description = "Enable or pause a recurring workflow schedule."
    parameters = {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "enabled": {"type": "boolean"},
        },
        "required": ["id", "enabled"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        entry = _studio(context).scheduler.set_enabled(
            str(arguments["id"]), bool(arguments["enabled"])
        )
        if entry is None:
            raise ToolExecutionError(f"No schedule with id '{arguments['id']}'.")
        state = "enabled" if entry.enabled else "paused"
        return ToolResult.success(
            f"Schedule {entry.id} {state}.", data=entry.model_dump(mode="json")
        )


# --------------------------------------------------------------------------
# sensitive actions (HIGH — require approval under the default policy)
# --------------------------------------------------------------------------
class MarketplaceInstallTool(_AutonomyTool):
    name = "marketplace_install"
    description = "Install a skill from the marketplace catalog by id."
    parameters = {
        "type": "object",
        "properties": {
            "id": {"type": "string"},
            "overwrite": {"type": "boolean", "default": False},
        },
        "required": ["id"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.HIGH

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..skills.errors import SkillError

        try:
            entry = _marketplace(context).install(
                str(arguments["id"]), overwrite=bool(arguments.get("overwrite", False))
            )
        except SkillError as exc:
            raise ToolExecutionError(exc.message) from exc
        return ToolResult.success(
            f"Installed skill '{entry.id}'.", data=entry.model_dump(mode="json")
        )


class MarketplaceRemoveTool(_AutonomyTool):
    name = "marketplace_remove"
    description = "Uninstall a skill by id."
    parameters = {
        "type": "object",
        "properties": {"id": {"type": "string"}},
        "required": ["id"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.HIGH

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..skills.errors import SkillError

        skill_id = str(arguments["id"])
        try:
            if not _marketplace(context).remove(skill_id):
                raise ToolExecutionError(f"Skill '{skill_id}' could not be removed.")
        except SkillError as exc:
            raise ToolExecutionError(exc.message) from exc
        return ToolResult.success(
            f"Removed skill '{skill_id}'.", data={"removed": skill_id}
        )


class LoadPluginsTool(_AutonomyTool):
    name = "load_plugins"
    description = (
        "Load discovered plugins into the tool registry. Refused unless the "
        "plugin ecosystem is enabled (loading a plugin executes its code)."
    )
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}
    permission_level = PermissionLevel.HIGH

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        infos = _studio(context).load_plugins()
        loaded = [i for i in infos if i.loaded]
        if not infos:
            return ToolResult.success("No plugins discovered.", data=[])
        lines = [
            f"{i.name}: {'loaded' if i.loaded else 'skipped'}"
            + (f" ({i.error})" if i.error else "")
            for i in infos
        ]
        return ToolResult.success(
            f"{len(loaded)}/{len(infos)} plugin(s) loaded:\n" + "\n".join(lines),
            data=[i.model_dump(mode="json") for i in infos],
        )


AUTONOMY_TOOLS: tuple[type[_AutonomyTool], ...] = (
    # introspection (SAFE)
    AutonomyStatusTool,
    ListSpecialistsTool,
    PlanDelegationsTool,
    ListWorkflowsTool,
    ListJobsTool,
    GetJobTool,
    ListSchedulesTool,
    DiagnoseErrorTool,
    MarketplaceListTool,
    MarketplaceSearchTool,
    ListPluginsTool,
    RemoteStatusTool,
    # actions (MODERATE)
    CoordinateAgentsTool,
    RunWorkflowTool,
    SubmitCoordinationTool,
    SubmitWorkflowTool,
    CancelJobTool,
    DeleteJobTool,
    ScheduleWorkflowTool,
    UnscheduleWorkflowTool,
    SetScheduleEnabledTool,
    # sensitive (HIGH)
    MarketplaceInstallTool,
    MarketplaceRemoveTool,
    LoadPluginsTool,
)
