"""Document studio routes (Phase 9).

Exposes the document engine (supported formats and libraries, the template
catalog and document inspection) over HTTP. Anything that creates, converts or
exports a document goes through the controlled ``/api/tools`` endpoint
instead, so permissions, approvals and auditing are never bypassed here.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from core.documents import DocumentKind, list_templates
from core.documents.errors import DocumentError
from core.documents.studio import DocumentStudio

router = APIRouter(prefix="/documents", tags=["documents"])


class InspectDocumentRequest(BaseModel):
    path: str = Field(..., description="Workspace-relative (or in-workspace absolute) document path.")


def _studio(request: Request) -> DocumentStudio:
    """The process-wide document studio, or HTTP 503 when unavailable."""
    studio = getattr(request.app.state.runtime, "documents", None)
    if studio is None:
        raise HTTPException(status_code=503, detail="The document studio is disabled.")
    if not studio.available:
        raise HTTPException(
            status_code=503,
            detail="No document libraries are available, so document operations are unavailable.",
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
async def document_status(request: Request) -> dict:
    """Document engine diagnostics: formats, libraries, templates, outputs."""
    studio = getattr(request.app.state.runtime, "documents", None)
    if studio is None:
        return {"enabled": False, "available": False}
    return {"enabled": True, **studio.status()}


@router.get("/templates", response_model=dict)
async def list_document_templates(
    request: Request,
    kind: str | None = Query(
        None,
        description="Only list templates of this kind: document | spreadsheet | presentation",
    ),
) -> dict:
    """The built-in document/spreadsheet/presentation templates."""
    selected: DocumentKind | None = None
    if kind:
        try:
            selected = DocumentKind(kind.strip().lower())
        except ValueError as exc:
            allowed = ", ".join(k.value for k in DocumentKind)
            raise HTTPException(
                status_code=400,
                detail=f"Unknown document kind '{kind}'. Allowed: {allowed}",
            ) from exc
    templates = list_templates(kind=selected)
    return {
        "templates": [t.model_dump(mode="json") for t in templates],
        "count": len(templates),
    }


@router.post("/inspect", response_model=dict)
async def inspect_document_metadata(payload: InspectDocumentRequest, request: Request) -> dict:
    """Inspect a document's metadata (format, kind, size, title, pages/words)."""
    studio = _studio(request)
    target = _resolve_inside(request.app.state.workspace.root, payload.path)
    if not target.exists():
        raise HTTPException(status_code=404, detail=f"File not found: {payload.path}")
    try:
        info = studio.engine.inspect(target)
    except DocumentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return info.model_dump(mode="json")
