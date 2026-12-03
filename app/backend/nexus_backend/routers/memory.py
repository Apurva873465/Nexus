"""Memory & project-intelligence routes (Phase 10).

Exposes the persistent memory system (counts, projects, preferences, task
history, skill usage, technical config, stored conversation) and the relevance
retrieval / project-context assembly over HTTP. Anything that writes, updates
or deletes memory goes through the controlled ``/api/tools`` endpoint instead,
so permissions, approvals and auditing are never bypassed here.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from core.memory.schemas import MemoryKind
from core.memory.studio import MemoryStudio

router = APIRouter(prefix="/memory", tags=["memory"])


class RecallRequest(BaseModel):
    query: str = ""
    project: str | None = None
    kind: str | None = None
    limit: int = Field(8, ge=1, le=50)
    min_score: float = Field(0.0, ge=0.0)
    method: str = Field("keyword", description="keyword | vector")


class ContextRequest(BaseModel):
    query: str = ""
    project: str | None = None
    limit: int | None = Field(None, ge=1, le=50)


def _studio(request: Request) -> MemoryStudio:
    """The process-wide memory studio, or HTTP 503 when unavailable."""
    studio = getattr(request.app.state.runtime, "memory", None)
    if studio is None:
        raise HTTPException(status_code=503, detail="The memory studio is disabled.")
    return studio


def _kind(value: str | None) -> MemoryKind | None:
    if not value:
        return None
    try:
        return MemoryKind(value.strip().lower())
    except ValueError as exc:
        allowed = ", ".join(k.value for k in MemoryKind)
        raise HTTPException(
            status_code=400, detail=f"Unknown memory kind '{value}'. Allowed: {allowed}"
        ) from exc


@router.get("/status", response_model=dict)
async def memory_status(request: Request) -> dict:
    """Memory diagnostics: availability, database path and per-category counts."""
    studio = getattr(request.app.state.runtime, "memory", None)
    if studio is None:
        return {"enabled": False, "available": False}
    return {"enabled": True, **studio.status()}


@router.get("/projects", response_model=dict)
async def list_projects(request: Request) -> dict:
    studio = _studio(request)
    projects = studio.engine.list_projects()
    return {"projects": [p.model_dump(mode="json") for p in projects], "count": len(projects)}


@router.get("/projects/{name}", response_model=dict)
async def get_project(name: str, request: Request) -> dict:
    studio = _studio(request)
    project = studio.engine.get_project(name)
    if project is None:
        raise HTTPException(status_code=404, detail=f"No project named '{name}'.")
    return project.model_dump(mode="json")


@router.get("/preferences", response_model=dict)
async def list_preferences(request: Request) -> dict:
    studio = _studio(request)
    prefs = studio.engine.list_preferences()
    return {"preferences": [p.model_dump(mode="json") for p in prefs], "count": len(prefs)}


@router.get("/tasks", response_model=dict)
async def list_tasks(
    request: Request,
    project: str | None = Query(None),
    status: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
) -> dict:
    studio = _studio(request)
    tasks = studio.engine.list_tasks(project=project, status=status, limit=limit)
    return {"tasks": [t.model_dump(mode="json") for t in tasks], "count": len(tasks)}


@router.get("/skills", response_model=dict)
async def list_skill_usage(
    request: Request,
    project: str | None = Query(None),
    skill: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
) -> dict:
    studio = _studio(request)
    usage = studio.engine.list_skill_usage(project=project, skill=skill, limit=limit)
    return {"usage": [u.model_dump(mode="json") for u in usage], "count": len(usage)}


@router.get("/config", response_model=dict)
async def list_config(request: Request) -> dict:
    studio = _studio(request)
    configs = studio.engine.list_configs()
    return {"config": [c.model_dump(mode="json") for c in configs], "count": len(configs)}


@router.get("/conversation", response_model=dict)
async def get_conversation(
    request: Request,
    project: str | None = Query(None),
    session_id: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
) -> dict:
    studio = _studio(request)
    turns = studio.engine.get_conversation(project=project, session_id=session_id, limit=limit)
    return {"turns": [t.model_dump(mode="json") for t in turns], "count": len(turns)}


@router.post("/recall", response_model=dict)
async def recall(payload: RecallRequest, request: Request) -> dict:
    """Return the memory entries most relevant to a query."""
    studio = _studio(request)
    hits = studio.engine.recall(
        payload.query,
        project=payload.project,
        kind=_kind(payload.kind),
        limit=payload.limit,
        min_score=payload.min_score,
        method=payload.method,
    )
    return {"hits": [h.model_dump(mode="json") for h in hits], "count": len(hits)}


@router.post("/context", response_model=dict)
async def build_context(payload: ContextRequest, request: Request) -> dict:
    """Assemble the context needed to resume a project."""
    studio = _studio(request)
    context = studio.engine.build_context(
        payload.query, project=payload.project, limit=payload.limit
    )
    return context.model_dump(mode="json")
