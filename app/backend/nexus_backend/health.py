"""Health-check logic and routes for the Nexus backend."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Request

from . import __version__

router = APIRouter(tags=["health"])


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def run_health_checks(request: Request) -> dict[str, object]:
    """Collect component health. Returns a status dict."""
    database = request.app.state.database
    workspace = request.app.state.workspace
    settings = request.app.state.settings

    checks = {
        "database": bool(database.health_check()),
        "database_file": database.db_path.exists(),
        "workspace_root": workspace.root.exists(),
        "environment": not settings.validate_environment(),
    }
    status = "ok" if all(checks.values()) else "degraded"
    return {"status": status, "checks": checks}


@router.get("/health")
async def health(request: Request) -> dict[str, object]:
    """Liveness probe: cheap, always reports the process is up."""
    settings = request.app.state.settings
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": __version__,
        "env": settings.nexus_env,
        "time": _now(),
    }


@router.get("/health/full")
async def health_full(request: Request) -> dict[str, object]:
    """Readiness probe: verifies database and workspace state."""
    settings = request.app.state.settings
    workspace = request.app.state.workspace
    result = run_health_checks(request)
    return {
        **result,
        "app": settings.app_name,
        "version": __version__,
        "root": str(workspace.root),
        "time": _now(),
    }
