"""Agent routes.

Exposes the agent brain to the desktop UI: run a task (blocking or streamed),
inspect the available tools, and cancel an in-flight run.
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from core.agent.schemas import AgentRequest, AgentResult

router = APIRouter(prefix="/agent", tags=["agent"])

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


def _agent(request: Request):
    return request.app.state.agent


@router.get("/tools")
async def list_tools(request: Request) -> list[dict]:
    """List the tools the agent can call, with their permission level."""
    agent = _agent(request)
    tools = []
    for spec in agent.registry.specs():
        tools.append(
            {
                "name": spec.name,
                "description": spec.description,
                "parameters": spec.parameters,
                "permission_level": spec.permission_level.name,
                "category": spec.category,
            }
        )
    return tools


@router.get("/limits")
async def get_limits(request: Request) -> dict:
    """Report the current execution limits and permission policy."""
    agent = _agent(request)
    limits = agent.limits
    return {
        "limits": {
            "max_steps": limits.max_steps,
            "max_iterations_per_step": limits.max_iterations_per_step,
            "max_tool_calls": limits.max_tool_calls,
            "max_tool_retries": limits.max_tool_retries,
            "max_model_retries": limits.max_model_retries,
            "timeout_seconds": limits.timeout_seconds,
        },
        "policy": agent.policy.describe(),
    }


@router.post("/run", response_model=AgentResult)
async def run_agent(payload: AgentRequest, request: Request) -> AgentResult:
    """Run the agent on a task and return the full result."""
    return await _agent(request).run(payload)


@router.post("/stream")
async def stream_agent(payload: AgentRequest, request: Request) -> StreamingResponse:
    """Run the agent and stream progress as Server-Sent Events.

    Each SSE ``data:`` line is a serialized :class:`AgentEvent`.
    """
    agent = _agent(request)

    async def event_source():
        async for event in agent.run_stream(payload):
            yield f"data: {event.model_dump_json()}\n\n"

    return StreamingResponse(
        event_source(), media_type="text/event-stream", headers=_SSE_HEADERS
    )


@router.post("/runs/{run_id}/cancel")
async def cancel_run(run_id: str, request: Request) -> dict:
    """Request cancellation of an in-flight run."""
    cancelled = _agent(request).cancel(run_id)
    return {"run_id": run_id, "cancelled": cancelled}
