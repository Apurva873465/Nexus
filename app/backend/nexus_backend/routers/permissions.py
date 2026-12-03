"""Permission, approval and audit routes (Phase 5).

Exposes the tool-permission system to the desktop UI:

- inspect / change the active permission mode and allow/deny lists,
- list pending approval requests and resolve them,
- review approval history (persisted in SQLite),
- review the recent execution audit log.

The approval broker pauses a risky tool call until a decision arrives here (or
the request expires and is denied, fail-safe).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel

from core.permissions.approvals import ApprovalStatus
from core.permissions.manager import PermissionManager

router = APIRouter(prefix="/permissions", tags=["permissions"])


class PermissionSettingsRequest(BaseModel):
    """Partial update of the permission configuration."""

    mode: str | None = None
    auto_approve_max: str | None = None
    denied_tools: list[str] | None = None
    allowed_tools: list[str] | None = None


class ApprovalDecisionRequest(BaseModel):
    approved: bool
    decided_by: str = "user"
    note: str | None = None


def _permissions(request: Request) -> PermissionManager:
    return request.app.state.permissions


@router.get("", response_model=dict)
async def get_permissions(request: Request) -> dict:
    """Return the active permission mode, thresholds and policy description."""
    return _permissions(request).describe()


@router.put("", response_model=dict)
async def update_permissions(
    payload: PermissionSettingsRequest, request: Request
) -> dict:
    """Update the permission mode and/or the allow/deny lists at runtime."""
    manager = _permissions(request)
    try:
        if payload.mode is not None:
            manager.set_mode(payload.mode)
        if payload.auto_approve_max is not None:
            manager.set_auto_approve_max(payload.auto_approve_max)
        if payload.denied_tools is not None:
            manager.set_denied_tools(payload.denied_tools)
        if payload.allowed_tools is not None:
            manager.set_allowed_tools(payload.allowed_tools)
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return manager.describe()


@router.get("/approvals", response_model=list[dict])
async def list_pending_approvals(request: Request) -> list[dict]:
    """List approval requests currently waiting for a decision."""
    pending = _permissions(request).approvals.pending()
    return [record.summary() for record in pending]


@router.get("/approvals/history", response_model=list[dict])
async def approval_history(
    request: Request,
    limit: int = Query(50, ge=1, le=500),
    status: str | None = Query(None, description="Filter by status"),
) -> list[dict]:
    """Return recent approval records (resolved and pending)."""
    resolved: ApprovalStatus | None = None
    if status:
        try:
            resolved = ApprovalStatus(status)
        except ValueError as exc:
            raise HTTPException(
                status_code=422, detail=f"Unknown approval status '{status}'."
            ) from exc
    records = _permissions(request).approvals.history_records(
        limit=limit, status=resolved
    )
    return [record.summary() for record in records]


@router.post("/approvals/{request_id}", response_model=dict)
async def decide_approval(
    request_id: str, payload: ApprovalDecisionRequest, request: Request
) -> dict:
    """Approve or deny a pending approval request (unblocks the waiting run)."""
    broker = _permissions(request).approvals
    resolved = broker.resolve(
        request_id,
        payload.approved,
        decided_by=payload.decided_by,
        note=payload.note,
    )
    if not resolved:
        raise HTTPException(
            status_code=404, detail=f"No pending approval '{request_id}'."
        )
    record = broker.get(request_id)
    return {
        "resolved": True,
        "id": request_id,
        "approved": payload.approved,
        "record": record.summary() if record is not None else None,
    }


@router.get("/audit", response_model=list[dict])
async def audit_log(
    request: Request,
    limit: int = Query(50, ge=1, le=500),
    run_id: str | None = Query(None, description="Filter by run id"),
) -> list[dict]:
    """Return the most recent tool executions (arguments redacted)."""
    entries = request.app.state.audit.recent(limit=limit, run_id=run_id)
    return [entry.summary() for entry in entries]
