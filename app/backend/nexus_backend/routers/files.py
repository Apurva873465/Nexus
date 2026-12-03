"""Workspace file-browsing routes (Phase 11).

Backs the desktop File Explorer, Output Gallery and previews: it lists
directories, returns text previews, and streams raw bytes for images/video/PDF
previews. Every path is confined to the workspace via ``resolve_within``.
"""

from __future__ import annotations

import mimetypes

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse

from core.tools.errors import ToolExecutionError
from core.tools.paths import resolve_within

router = APIRouter(prefix="/files", tags=["files"])

# Files above this size are not inlined as text previews.
_TEXT_PREVIEW_LIMIT = 200_000


def _workspace_root(request: Request):
    return request.app.state.workspace.root


def _resolve(request: Request, path: str):
    try:
        return resolve_within(_workspace_root(request), path)
    except ToolExecutionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/list", response_model=dict)
async def list_directory(
    request: Request,
    path: str = Query(".", description="Workspace-relative directory"),
    max_entries: int = Query(500, ge=1, le=5000),
) -> dict:
    """List the entries of a workspace directory (folders first)."""
    target = _resolve(request, path)
    if not target.exists():
        raise HTTPException(status_code=404, detail=f"Path not found: {path}")
    if not target.is_dir():
        raise HTTPException(status_code=400, detail=f"Not a directory: {path}")

    entries = sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
    items = []
    for entry in entries[:max_entries]:
        try:
            stat = entry.stat()
            size = stat.st_size
            modified = stat.st_mtime
        except OSError:
            size = 0
            modified = 0.0
        rel = entry.relative_to(_workspace_root(request)).as_posix()
        items.append(
            {
                "name": entry.name,
                "path": rel,
                "is_dir": entry.is_dir(),
                "size": size,
                "modified": modified,
            }
        )
    parent = ""
    if target != _workspace_root(request):
        parent = target.parent.relative_to(_workspace_root(request)).as_posix()

    return {
        "path": target.relative_to(_workspace_root(request)).as_posix() or ".",
        "parent": parent,
        "entries": items,
        "count": len(entries),
    }


@router.get("/read", response_model=dict)
async def read_text(
    request: Request,
    path: str = Query(..., description="Workspace-relative file path"),
    max_bytes: int = Query(20_000, ge=1, le=_TEXT_PREVIEW_LIMIT),
) -> dict:
    """Return a text preview of a workspace file."""
    target = _resolve(request, path)
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail=f"File not found: {path}")
    try:
        raw = target.read_bytes()[: max_bytes + 1]
    except OSError as exc:
        raise HTTPException(status_code=400, detail=f"Could not read file: {exc}") from exc
    truncated = len(raw) > max_bytes
    return {
        "path": path,
        "text": raw[:max_bytes].decode("utf-8", errors="replace"),
        "truncated": truncated,
        "bytes": target.stat().st_size,
    }


@router.get("/download")
async def download(request: Request, path: str = Query(...)) -> FileResponse:
    """Stream a workspace file's raw bytes (used for image/media/PDF previews)."""
    target = _resolve(request, path)
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=404, detail=f"File not found: {path}")
    media_type, _ = mimetypes.guess_type(target.name)
    return FileResponse(target, media_type=media_type or "application/octet-stream")
