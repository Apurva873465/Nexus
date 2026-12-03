"""Video & media studio routes (Phase 6).

Exposes the media engine (FFmpeg status, export profiles, capability presets,
media inspection and render-job tracking) over HTTP. Anything that actually
edits or renders goes through the controlled ``/api/tools`` endpoint instead,
so permissions, approvals and auditing are never bypassed here.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from core.media import (
    capability_names,
    list_capabilities,
    list_profiles,
    probe,
)
from core.media.errors import MediaError
from core.media.studio import MediaStudio

router = APIRouter(prefix="/media", tags=["media"])


class InspectRequest(BaseModel):
    path: str = Field(..., description="Workspace-relative (or in-workspace absolute) media path.")


def _studio(request: Request) -> MediaStudio:
    """The process-wide media studio, or HTTP 503 when unavailable."""
    studio = getattr(request.app.state.runtime, "media", None)
    if studio is None:
        raise HTTPException(status_code=503, detail="The media studio is disabled.")
    if not studio.available:
        raise HTTPException(
            status_code=503,
            detail="FFmpeg/ffprobe were not found, so media operations are unavailable.",
        )
    return studio


def _resolve_inside(workspace_root: Path, value: str) -> Path:
    """Resolve *value* and require it to live inside the workspace."""
    root = Path(workspace_root).resolve()
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = root / candidate
    try:
        resolved = candidate.resolve()
        resolved.relative_to(root)
    except (ValueError, OSError) as exc:
        raise HTTPException(
            status_code=400, detail=f"Path '{value}' is outside the Nexus workspace."
        ) from exc
    return resolved


@router.get("/status", response_model=dict)
async def media_status(request: Request) -> dict:
    """Media engine diagnostics: FFmpeg, font, profiles, TTS and asset providers."""
    studio = getattr(request.app.state.runtime, "media", None)
    if studio is None:
        return {"enabled": False, "available": False}
    return {"enabled": True, **studio.status()}


@router.get("/profiles", response_model=dict)
async def list_export_profiles(request: Request) -> dict:
    """The available export profiles (resolution + codecs)."""
    profiles = list_profiles()
    return {
        "profiles": [p.model_dump() for p in profiles],
        "count": len(profiles),
    }


@router.get("/capabilities", response_model=dict)
async def list_video_capabilities(
    request: Request,
    kind: str | None = Query(None, description="Only list capabilities of this kind: create | edit"),
) -> dict:
    """The advanced video capability presets (Shorts, Reels, explainer, ...)."""
    caps = list_capabilities()
    if kind:
        caps = [c for c in caps if c.kind == kind]
    return {
        "capabilities": [
            {
                "name": c.name,
                "description": c.description,
                "kind": c.kind,
                "profile": c.profile,
                "burn_captions": c.burn_captions,
                "add_music": c.add_music,
                "visual_style": c.visual_style,
                "words_per_minute": c.words_per_minute,
                "notes": c.notes,
            }
            for c in caps
        ],
        "count": len(caps),
        "all": capability_names(),
    }


@router.post("/inspect", response_model=dict)
async def inspect_media(payload: InspectRequest, request: Request) -> dict:
    """Inspect a media file's metadata (duration, resolution, codecs, streams)."""
    studio = _studio(request)
    target = _resolve_inside(request.app.state.workspace.root, payload.path)
    if not target.exists():
        raise HTTPException(status_code=404, detail=f"File not found: {payload.path}")
    try:
        info = await probe(studio.client, target)
    except MediaError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return info.model_dump(mode="json")


@router.get("/renders", response_model=dict)
async def list_renders(
    request: Request,
    active_only: bool = Query(False, description="Only queued/running jobs."),
) -> dict:
    """List tracked render jobs and their progress."""
    studio = _studio(request)
    jobs = studio.render.list(active_only=active_only)
    return {
        "jobs": [j.model_dump(mode="json") for j in jobs],
        "count": len(jobs),
        "summary": studio.render.summary(),
    }


@router.get("/renders/{job_id}", response_model=dict)
async def get_render(job_id: str, request: Request) -> dict:
    """Return one render job's status and progress."""
    studio = _studio(request)
    if not studio.render.has(job_id):
        raise HTTPException(status_code=404, detail=f"No render job with id '{job_id}'.")
    return studio.render.get(job_id).model_dump(mode="json")


@router.post("/renders/{job_id}/cancel", response_model=dict)
async def cancel_render(job_id: str, request: Request) -> dict:
    """Cancel a queued/running render job."""
    studio = _studio(request)
    if not studio.render.has(job_id):
        raise HTTPException(status_code=404, detail=f"No render job with id '{job_id}'.")
    cancelled = studio.render.cancel(job_id)
    return {"id": job_id, "cancelled": cancelled}
