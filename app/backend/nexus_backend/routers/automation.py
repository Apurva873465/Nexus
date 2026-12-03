"""Browser & desktop automation routes (Phase 8).

Read-only views over the automation studio: the action catalog, availability and
the (redacted) action log. Anything that actually drives the browser or the
desktop goes through the controlled ``/api/tools`` endpoint instead, so
permissions, approvals and auditing are never bypassed here.
"""

from __future__ import annotations

from fastapi import APIRouter, Query, Request

from core.automation import (
    BROWSER_ACTIONS,
    DESKTOP_ACTIONS,
    FORBIDDEN_ACTIONS,
    classify_browser,
    classify_desktop,
)
from core.automation.studio import AutomationStudio

router = APIRouter(prefix="/automation", tags=["automation"])


@router.get("/status", response_model=dict)
async def automation_status(request: Request) -> dict:
    """Automation availability, action catalog and log summary."""
    studio: AutomationStudio | None = getattr(request.app.state.runtime, "automation", None)
    if studio is None:
        return {"enabled": False}
    return studio.status()


@router.get("/actions", response_model=dict)
async def automation_actions(request: Request) -> dict:
    """The canonical browser/desktop action vocabulary and the blocked set."""
    return {
        "browser": list(BROWSER_ACTIONS),
        "desktop": list(DESKTOP_ACTIONS),
        "forbidden": sorted(FORBIDDEN_ACTIONS),
    }


@router.get("/history", response_model=dict)
async def automation_history(
    request: Request,
    limit: int = Query(20, ge=1, le=200, description="How many recent actions to return."),
) -> dict:
    """The recent (redacted) automation actions, newest last."""
    studio: AutomationStudio | None = getattr(request.app.state.runtime, "automation", None)
    if studio is None:
        return {"enabled": False, "history": [], "count": 0}
    history = studio.history(limit)
    return {"enabled": True, "history": history, "count": len(history)}


@router.get("/classify", response_model=dict)
async def classify_action(
    request: Request,
    kind: str = Query(..., pattern="^(browser|desktop)$", description="browser | desktop"),
    action: str = Query(..., description="The action to classify."),
    url: str | None = Query(None, description="Target URL (browser navigate only)."),
) -> dict:
    """Preview the risk classification for an action (no side effects)."""
    params = {"url": url} if url else {}
    risk = classify_browser(action, params) if kind == "browser" else classify_desktop(action, params)
    return {"kind": kind, "action": action, "risky": risk.risky, "reason": risk.reason, "sensitive": risk.sensitive}
