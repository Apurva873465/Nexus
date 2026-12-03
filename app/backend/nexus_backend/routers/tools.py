"""Tool catalog and direct-execution routes (Phase 5).

Lists the tools Nexus can run (grouped by category, searchable) and allows a
single tool call to be executed directly. Direct calls go through the *same*
:class:`~core.execution.runner.ToolRunner` the agent uses, so validation,
permission checks, approvals and auditing all still apply.
"""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field

from core.execution.runner import ToolRunner
from core.tools.base import ToolContext

router = APIRouter(prefix="/tools", tags=["tools"])


class RunToolRequest(BaseModel):
    arguments: dict = Field(default_factory=dict)


def _runner(request: Request) -> ToolRunner:
    return request.app.state.runner


def _spec_payload(spec) -> dict:
    return {
        "name": spec.name,
        "description": spec.description,
        "parameters": spec.parameters,
        "permission_level": spec.permission_level.name,
        "category": spec.category,
    }


@router.get("", response_model=dict)
async def list_tools(
    request: Request,
    category: str | None = Query(None, description="Only tools in this category"),
    query: str | None = Query(None, description="Case-insensitive name/description search"),
) -> dict:
    """List the tools Nexus can run, with their permission level and category."""
    registry = _runner(request).registry
    if query:
        names = registry.search(query)
    elif category:
        names = registry.by_category(category)
    else:
        names = registry.names()
    specs = [_spec_payload(spec) for spec in registry.specs(names)]
    return {
        "tools": specs,
        "categories": registry.categories(),
        "count": len(specs),
    }


@router.get("/categories", response_model=dict)
async def list_categories(request: Request) -> dict:
    """Map each tool category to the tools in it."""
    return _runner(request).registry.categories()


@router.post("/{tool_name}/run", response_model=dict)
async def run_tool(
    tool_name: str, payload: RunToolRequest, request: Request
) -> dict:
    """Run a single tool call through the controlled pipeline."""
    runner = _runner(request)
    metadata = {"runtime": runner.runtime} if runner.runtime is not None else {}
    context = ToolContext(
        workspace_root=request.app.state.workspace.root,
        run_id=uuid.uuid4().hex,
        metadata=metadata,
    )
    outcome = await runner.run_call(tool_name, payload.arguments, context=context)
    return {
        "tool": outcome.name,
        "ok": outcome.ok,
        "output": outcome.output,
        "error": outcome.error,
        "denied": outcome.denied,
        "approval": outcome.approval,
        "latency_ms": outcome.latency_ms,
        "category": outcome.category,
        "level": outcome.level,
    }
