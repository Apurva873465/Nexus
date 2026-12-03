"""Advanced autonomous-agent routes (Phase 13).

Exposes the autonomy studio over HTTP: specialist roles, multi-agent
coordination, reusable workflows, background jobs, recurring schedules,
automatic error diagnosis, the skill marketplace, the plugin surface and the
optional remote-access status. Anything that runs agents/workflows, schedules
work or installs code is a state-changing action and is also reachable through
the controlled ``/api/tools`` endpoint, which keeps permissions, approvals and
auditing in one place.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from core.autonomy.studio import AutonomyStudio
from core.skills.errors import SkillError, SkillInstallError, SkillNotFoundError

router = APIRouter(prefix="/autonomy", tags=["autonomy"])


class PlanRequest(BaseModel):
    message: str = Field(..., min_length=1)


class CoordinateRequest(BaseModel):
    message: str = Field(..., min_length=1)
    goal: str | None = None


class SubmitCoordinationRequest(BaseModel):
    message: str = Field(..., min_length=1)
    goal: str | None = None


class SubmitWorkflowRequest(BaseModel):
    workflow_id: str = Field(..., min_length=1)
    label: str = ""


class ScheduleRequest(BaseModel):
    workflow_id: str = Field(..., min_length=1)
    interval_seconds: float = Field(..., gt=0)
    label: str = ""
    first_delay_seconds: float | None = Field(None, ge=0)
    enabled: bool = True


class DiagnoseRequest(BaseModel):
    error: str = Field(..., min_length=1)
    context: str = ""


def _studio(request: Request) -> AutonomyStudio:
    """The process-wide autonomy studio, or HTTP 503 when unavailable."""
    studio = getattr(request.app.state, "autonomy", None)
    if studio is None:
        raise HTTPException(status_code=503, detail="The autonomy subsystem is disabled.")
    return studio


def _translate(exc: SkillError) -> HTTPException:
    if isinstance(exc, SkillNotFoundError):
        return HTTPException(status_code=404, detail=exc.message)
    if isinstance(exc, SkillInstallError):
        return HTTPException(status_code=400, detail=exc.message)
    return HTTPException(status_code=500, detail=exc.message)


# --------------------------------------------------------------------------
# status & specialists
# --------------------------------------------------------------------------
@router.get("/status", response_model=dict)
async def autonomy_status(request: Request) -> dict:
    """Autonomy diagnostics: specialists, workflows, jobs, schedules, remote."""
    studio = getattr(request.app.state, "autonomy", None)
    if studio is None:
        return {"enabled": False}
    return {"enabled": True, **studio.status()}


@router.get("/specialists", response_model=dict)
async def list_specialists(request: Request) -> dict:
    studio = _studio(request)
    specs = studio.specialists.list()
    items = [
        {"role": s.role.value, "name": s.name, "description": s.description} for s in specs
    ]
    return {"specialists": items, "count": len(items)}


@router.post("/plan", response_model=dict)
async def plan(payload: PlanRequest, request: Request) -> dict:
    """Preview the specialist delegations derived from a request (no run)."""
    studio = _studio(request)
    delegations = studio.plan(payload.message)
    return {"delegations": delegations, "count": len(delegations)}


# --------------------------------------------------------------------------
# coordination
# --------------------------------------------------------------------------
@router.post("/coordinate", response_model=dict)
async def coordinate(payload: CoordinateRequest, request: Request) -> dict:
    """Run a multi-agent coordination synchronously and return the result."""
    studio = _studio(request)
    result = await studio.coordinate(payload.message, goal=payload.goal)
    return result.model_dump(mode="json")


# --------------------------------------------------------------------------
# workflows
# --------------------------------------------------------------------------
@router.get("/workflows", response_model=dict)
async def list_workflows(request: Request, query: str | None = Query(None)) -> dict:
    studio = _studio(request)
    workflows = studio.library.search(query) if query else studio.library.list()
    return {
        "workflows": [w.model_dump(mode="json") for w in workflows],
        "count": len(workflows),
    }


@router.get("/workflows/{workflow_id}", response_model=dict)
async def get_workflow(workflow_id: str, request: Request) -> dict:
    studio = _studio(request)
    definition = studio.library.get(workflow_id)
    if definition is None:
        raise HTTPException(status_code=404, detail=f"Unknown workflow '{workflow_id}'.")
    return definition.model_dump(mode="json")


@router.post("/workflows/{workflow_id}/run", response_model=dict)
async def run_workflow(workflow_id: str, request: Request) -> dict:
    """Run a workflow synchronously and return the run report."""
    studio = _studio(request)
    if studio.library.get(workflow_id) is None:
        raise HTTPException(status_code=404, detail=f"Unknown workflow '{workflow_id}'.")
    return await studio.run_workflow(workflow_id)


# --------------------------------------------------------------------------
# background jobs
# --------------------------------------------------------------------------
@router.get("/jobs", response_model=dict)
async def list_jobs(
    request: Request,
    status: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
) -> dict:
    studio = _studio(request)
    jobs = studio.jobs.list()
    if status:
        wanted = status.strip().lower()
        jobs = [j for j in jobs if j.status.value == wanted]
    jobs = jobs[:limit]
    return {"jobs": [j.model_dump(mode="json") for j in jobs], "count": len(jobs)}


@router.get("/jobs/{job_id}", response_model=dict)
async def get_job(job_id: str, request: Request) -> dict:
    studio = _studio(request)
    job = studio.jobs.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"No job with id '{job_id}'.")
    return job.model_dump(mode="json")


@router.post("/jobs/coordination", response_model=dict)
async def submit_coordination(payload: SubmitCoordinationRequest, request: Request) -> dict:
    """Submit a multi-agent coordination run as a background job."""
    studio = _studio(request)
    job = studio.submit_coordination(payload.message, goal=payload.goal)
    return job.model_dump(mode="json")


@router.post("/jobs/workflow", response_model=dict)
async def submit_workflow(payload: SubmitWorkflowRequest, request: Request) -> dict:
    """Submit a workflow run as a background job."""
    studio = _studio(request)
    if studio.library.get(payload.workflow_id) is None:
        raise HTTPException(
            status_code=404, detail=f"Unknown workflow '{payload.workflow_id}'."
        )
    job = studio.submit_workflow(payload.workflow_id, label=payload.label)
    return job.model_dump(mode="json")


@router.post("/jobs/{job_id}/cancel", response_model=dict)
async def cancel_job(job_id: str, request: Request) -> dict:
    studio = _studio(request)
    if not studio.jobs.cancel(job_id):
        raise HTTPException(
            status_code=409, detail=f"Job '{job_id}' is not running or does not exist."
        )
    return {"cancelled": job_id}


@router.delete("/jobs/{job_id}", response_model=dict)
async def delete_job(job_id: str, request: Request) -> dict:
    studio = _studio(request)
    if not studio.jobs.delete(job_id):
        raise HTTPException(
            status_code=409,
            detail=f"Job '{job_id}' is still running or does not exist.",
        )
    return {"deleted": job_id}


# --------------------------------------------------------------------------
# schedules
# --------------------------------------------------------------------------
@router.get("/schedules", response_model=dict)
async def list_schedules(request: Request) -> dict:
    studio = _studio(request)
    entries = studio.scheduler.list()
    return {"schedules": [e.model_dump(mode="json") for e in entries], "count": len(entries)}


@router.post("/schedules", response_model=dict)
async def add_schedule(payload: ScheduleRequest, request: Request) -> dict:
    studio = _studio(request)
    if studio.library.get(payload.workflow_id) is None:
        raise HTTPException(
            status_code=404, detail=f"Unknown workflow '{payload.workflow_id}'."
        )
    entry = studio.scheduler.add(
        payload.workflow_id,
        payload.interval_seconds,
        label=payload.label,
        enabled=payload.enabled,
        first_delay_seconds=payload.first_delay_seconds,
    )
    return entry.model_dump(mode="json")


@router.delete("/schedules/{schedule_id}", response_model=dict)
async def remove_schedule(schedule_id: str, request: Request) -> dict:
    studio = _studio(request)
    if not studio.scheduler.remove(schedule_id):
        raise HTTPException(status_code=404, detail=f"No schedule with id '{schedule_id}'.")
    return {"removed": schedule_id}


@router.post("/schedules/{schedule_id}/enabled", response_model=dict)
async def set_schedule_enabled(
    schedule_id: str,
    request: Request,
    enabled: bool = Query(True),
) -> dict:
    studio = _studio(request)
    entry = studio.scheduler.set_enabled(schedule_id, enabled)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"No schedule with id '{schedule_id}'.")
    return entry.model_dump(mode="json")


# --------------------------------------------------------------------------
# diagnosis
# --------------------------------------------------------------------------
@router.post("/diagnose", response_model=dict)
async def diagnose(payload: DiagnoseRequest, request: Request) -> dict:
    """Diagnose an error string and suggest a fix (no model call)."""
    studio = _studio(request)
    diagnosis = studio.diagnoser.diagnose(payload.error, context=payload.context)
    return diagnosis.model_dump(mode="json")


# --------------------------------------------------------------------------
# marketplace
# --------------------------------------------------------------------------
@router.get("/marketplace", response_model=dict)
async def marketplace_catalog(request: Request) -> dict:
    studio = _studio(request)
    if studio.marketplace is None:
        raise HTTPException(status_code=503, detail="The skill marketplace is unavailable.")
    entries = studio.marketplace.catalog()
    return {"skills": [e.model_dump(mode="json") for e in entries], "count": len(entries)}


@router.get("/marketplace/installed", response_model=dict)
async def marketplace_installed(request: Request) -> dict:
    studio = _studio(request)
    if studio.marketplace is None:
        raise HTTPException(status_code=503, detail="The skill marketplace is unavailable.")
    entries = studio.marketplace.installed()
    return {"skills": [e.model_dump(mode="json") for e in entries], "count": len(entries)}


@router.get("/marketplace/search", response_model=dict)
async def marketplace_search(request: Request, q: str = Query("")) -> dict:
    studio = _studio(request)
    if studio.marketplace is None:
        raise HTTPException(status_code=503, detail="The skill marketplace is unavailable.")
    entries = studio.marketplace.search(q)
    return {"skills": [e.model_dump(mode="json") for e in entries], "count": len(entries)}


@router.post("/marketplace/{entry_id}/install", response_model=dict)
async def marketplace_install(
    entry_id: str,
    request: Request,
    overwrite: bool = Query(False),
) -> dict:
    """Install a catalog skill (writes files; requires the marketplace)."""
    studio = _studio(request)
    if studio.marketplace is None:
        raise HTTPException(status_code=503, detail="The skill marketplace is unavailable.")
    try:
        entry = studio.marketplace.install(entry_id, overwrite=overwrite)
    except SkillError as exc:
        raise _translate(exc) from exc
    return entry.model_dump(mode="json")


@router.delete("/marketplace/{entry_id}", response_model=dict)
async def marketplace_remove(
    entry_id: str,
    request: Request,
    confirm: bool = Query(False, description="Must be true to uninstall the skill."),
) -> dict:
    """Uninstall a skill (destructive; requires ``confirm=true``)."""
    if not confirm:
        raise HTTPException(
            status_code=428, detail="Skill removal requires confirm=true."
        )
    studio = _studio(request)
    if studio.marketplace is None:
        raise HTTPException(status_code=503, detail="The skill marketplace is unavailable.")
    try:
        studio.marketplace.remove(entry_id)
    except SkillError as exc:
        raise _translate(exc) from exc
    return {"removed": entry_id}


# --------------------------------------------------------------------------
# plugins & remote
# --------------------------------------------------------------------------
@router.get("/plugins", response_model=dict)
async def list_plugins(request: Request) -> dict:
    studio = _studio(request)
    if studio.plugins is None:
        return {"plugins": [], "count": 0, "allowed": False}
    infos = studio.plugins.discover()
    return {
        "plugins": [i.model_dump(mode="json") for i in infos],
        "count": len(infos),
        "allowed": studio.plugins.allow_code,
    }


@router.post("/plugins/load", response_model=dict)
async def load_plugins(request: Request) -> dict:
    """Load discovered plugins (refused unless the plugin ecosystem is enabled)."""
    studio = _studio(request)
    infos = studio.load_plugins()
    return {"plugins": [i.model_dump(mode="json") for i in infos], "count": len(infos)}


@router.get("/remote", response_model=dict)
async def remote_status(request: Request) -> dict:
    studio = _studio(request)
    return studio.remote.status().model_dump(mode="json")
