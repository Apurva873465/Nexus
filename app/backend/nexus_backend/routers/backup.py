"""Backup & restore routes (Phase 12).

Exposes the backup subsystem over HTTP: list/create/inspect archives and
restore or delete them. Restore and delete require an explicit ``confirm`` flag
because both change durable state; a restore additionally writes a ``pre-restore``
safety archive first.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from core.backup import BackupError, BackupManager, BackupNotFoundError, BackupValidationError

router = APIRouter(prefix="/backup", tags=["backup"])


class CreateBackupRequest(BaseModel):
    label: str = Field("", max_length=60, description="Optional short human label.")


def _manager(request: Request) -> BackupManager:
    """The process-wide backup manager, or HTTP 503 when unavailable."""
    manager = getattr(request.app.state, "backups", None)
    if manager is None or not manager.enabled:
        raise HTTPException(status_code=503, detail="The backup subsystem is disabled.")
    return manager


def _translate(exc: BackupError) -> HTTPException:
    if isinstance(exc, BackupNotFoundError):
        return HTTPException(status_code=404, detail=exc.message)
    if isinstance(exc, BackupValidationError):
        return HTTPException(status_code=400, detail=exc.message)
    return HTTPException(status_code=500, detail=exc.message)


@router.get("/status", response_model=dict)
async def backup_status(request: Request) -> dict:
    """Backup diagnostics: directory, archive count and the latest archive."""
    manager = getattr(request.app.state, "backups", None)
    if manager is None:
        return {"enabled": False}
    return manager.status()


@router.get("", response_model=dict)
@router.get("/", response_model=dict, include_in_schema=False)
async def list_backups(request: Request) -> dict:
    """List every backup archive, oldest first."""
    manager = _manager(request)
    items = manager.list()
    return {"backups": items, "count": len(items)}


@router.post("", response_model=dict)
@router.post("/", response_model=dict, include_in_schema=False)
async def create_backup(payload: CreateBackupRequest, request: Request) -> dict:
    """Create a new archive of the current durable state."""
    manager = _manager(request)
    try:
        return manager.create(label=payload.label)
    except BackupError as exc:
        raise _translate(exc) from exc


@router.get("/{name}", response_model=dict)
async def inspect_backup(name: str, request: Request) -> dict:
    """Return one archive's metadata and manifest."""
    manager = _manager(request)
    try:
        return manager.inspect(name)
    except BackupError as exc:
        raise _translate(exc) from exc


@router.post("/{name}/restore", response_model=dict)
async def restore_backup(
    name: str,
    request: Request,
    confirm: bool = Query(False, description="Must be true to perform the restore."),
) -> dict:
    """Restore an archive over the live state (writes a safety backup first)."""
    manager = _manager(request)
    try:
        return manager.restore(name, confirm=confirm)
    except BackupError as exc:
        raise _translate(exc) from exc


@router.delete("/{name}", response_model=dict)
async def delete_backup(
    name: str,
    request: Request,
    confirm: bool = Query(False, description="Must be true to delete the archive."),
) -> dict:
    """Delete one archive."""
    manager = _manager(request)
    try:
        return manager.delete(name, confirm=confirm)
    except BackupError as exc:
        raise _translate(exc) from exc
