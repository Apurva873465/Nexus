"""Image studio routes (Phase 7).

Exposes the image engine (Pillow/OpenCV status, export profiles, capability
presets, generation providers and image inspection) over HTTP. Anything that
actually edits or generates an image goes through the controlled
``/api/tools`` endpoint instead, so permissions, approvals and auditing are
never bypassed here.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from core.images import capability_names, inspect_image, list_capabilities, list_profiles
from core.images.errors import ImageError
from core.images.studio import ImageStudio

router = APIRouter(prefix="/images", tags=["images"])


class InspectImageRequest(BaseModel):
    path: str = Field(..., description="Workspace-relative (or in-workspace absolute) image path.")
    colors: int = Field(5, description="Number of dominant colours to report.")


def _studio(request: Request) -> ImageStudio:
    """The process-wide image studio, or HTTP 503 when unavailable."""
    studio = getattr(request.app.state.runtime, "images", None)
    if studio is None:
        raise HTTPException(status_code=503, detail="The image studio is disabled.")
    if not studio.available:
        raise HTTPException(
            status_code=503,
            detail="The image engine (Pillow) is not available, so image operations are unavailable.",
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
async def image_status(request: Request) -> dict:
    """Image engine diagnostics: Pillow/OpenCV/Numpy, profiles, providers."""
    studio = getattr(request.app.state.runtime, "images", None)
    if studio is None:
        return {"enabled": False, "available": False}
    return {"enabled": True, **studio.status()}


@router.get("/profiles", response_model=dict)
async def list_image_profiles(request: Request) -> dict:
    """The available image export profiles (format + size + quality)."""
    profiles = list_profiles()
    return {
        "profiles": [p.model_dump() for p in profiles],
        "count": len(profiles),
    }


@router.get("/capabilities", response_model=dict)
async def list_image_capability_presets(
    request: Request,
    kind: str | None = Query(None, description="Only list capabilities of this kind: create | edit"),
) -> dict:
    """The image workflow presets (poster, logo, thumbnail, ...)."""
    caps = list_capabilities()
    if kind:
        caps = [c for c in caps if c.kind == kind]
    return {
        "capabilities": [c.model_dump() for c in caps],
        "count": len(caps),
        "all": capability_names(),
    }


@router.post("/inspect", response_model=dict)
async def inspect_image_metadata(payload: InspectImageRequest, request: Request) -> dict:
    """Inspect an image's metadata (format, size, mode, dominant colours, EXIF)."""
    _studio(request)
    target = _resolve_inside(request.app.state.workspace.root, payload.path)
    if not target.exists():
        raise HTTPException(status_code=404, detail=f"File not found: {payload.path}")
    try:
        info = inspect_image(target, colors=max(0, payload.colors))
    except ImageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return info.model_dump(mode="json")
