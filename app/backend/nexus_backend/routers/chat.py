"""Chat routes: non-streaming and streaming completions.

These delegate to the :class:`~core.llm.manager.ProviderManager`, which picks
the provider/model from the request (explicit, per-task, or default).
"""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from core.llm.errors import ProviderError
from core.llm.schemas import ChatRequest, ChatResponse, StreamEvent

router = APIRouter(prefix="/chat", tags=["chat"])

_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


@router.post("", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    """Send a conversation and return the full completion."""
    manager = request.app.state.provider_manager
    return await manager.chat(payload)


@router.post("/stream")
async def chat_stream(payload: ChatRequest, request: Request) -> StreamingResponse:
    """Send a conversation and stream the completion as Server-Sent Events.

    Each SSE ``data:`` line is a serialized :class:`StreamEvent`
    (``start`` / ``delta`` / ``done`` / ``error``).
    """
    manager = request.app.state.provider_manager
    payload = payload.model_copy(update={"stream": True})

    async def event_source():
        try:
            async for event in manager.stream_chat(payload):
                yield f"data: {event.model_dump_json()}\n\n"
        except ProviderError as exc:
            error = StreamEvent(type="error", error=exc.message, provider=exc.provider)
            yield f"data: {error.model_dump_json()}\n\n"

    return StreamingResponse(
        event_source(), media_type="text/event-stream", headers=_SSE_HEADERS
    )
