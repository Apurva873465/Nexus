"""Pytest configuration and shared test helpers.

Makes the backend package and the project ``core`` package importable, and
provides a mock HTTP API that emulates OpenAI-compatible + Ollama responses so
the LLM engine can be tested without network access.
"""

from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path
from typing import Any, Callable

import httpx
import pytest


def pytest_configure(config: pytest.Config) -> None:
    """Silence a known third-party deprecation emitted on TestClient import.

    Starlette 1.10 warns that ``httpx`` support in ``starlette.testclient`` is
    deprecated in favour of ``httpx2``. Nexus' own tests use ``httpx`` directly
    (``httpx.MockTransport``), so the warning is noise here. This registers a
    single pytest warning filter (via the supported ini mechanism) rather than a
    broad global one, leaving every other warning visible.
    """
    config.addinivalue_line(
        "filterwarnings",
        "ignore:Using `httpx` with `starlette.testclient` is deprecated"
        ":starlette.exceptions.StarletteDeprecationWarning",
    )

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

_BACKEND_DIR = _PROJECT_ROOT / "app" / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from core.llm.schemas import ChatResponse  # noqa: E402
from core.llm.transport import HttpTransport  # noqa: E402


class MockAPI:
    """Callable httpx handler that emulates provider HTTP endpoints."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.force_status: int | None = None
        self.fail_times = 0  # number of leading 429/500 responses to emit
        # When set, chat completions return a tool-call message instead of text.
        self.tool_calls: list[dict] | None = None

    # -- helpers ---------------------------------------------------------
    def last_body(self) -> dict:
        return json.loads(self.requests[-1].content.decode("utf-8"))

    def urls(self) -> list[str]:
        return [str(r.url) for r in self.requests]

    # -- handler ---------------------------------------------------------
    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)

        if self.fail_times > 0:
            self.fail_times -= 1
            return httpx.Response(429, headers={"retry-after": "0"}, json={"error": "slow down"})
        if self.force_status is not None:
            return httpx.Response(self.force_status, json={"error": "forced"})

        path = request.url.path
        if path.endswith("/chat/completions"):
            body = json.loads(request.content.decode("utf-8"))
            if body.get("stream"):
                sse = (
                    'data: {"choices":[{"delta":{"content":"Hel"}}]}\n\n'
                    'data: {"choices":[{"delta":{"content":"lo"}}]}\n\n'
                    "data: [DONE]\n\n"
                )
                return httpx.Response(
                    200, text=sse, headers={"content-type": "text/event-stream"}
                )
            return httpx.Response(
                200,
                json={
                    "model": body.get("model", "m"),
                    "choices": [
                        {
                            "message": {
                                "role": "assistant",
                                "content": "" if self.tool_calls else "hello world",
                                **({"tool_calls": self.tool_calls} if self.tool_calls else {}),
                            },
                            "finish_reason": "tool_calls" if self.tool_calls else "stop",
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 3,
                        "completion_tokens": 2,
                        "total_tokens": 5,
                    },
                },
            )
        if path.endswith("/api/tags"):
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"name": "qwen3:0.6b", "model": "qwen3:0.6b", "size": 123},
                        {"name": "qwen2.5-coder:3b", "model": "qwen2.5-coder:3b", "size": 456},
                    ]
                },
            )
        if path.endswith("/models"):
            return httpx.Response(
                200, json={"data": [{"id": "model-a"}, {"id": "model-b", "name": "Model B"}]}
            )
        return httpx.Response(404, json={"error": f"no route for {path}"})


@pytest.fixture
def mock_api() -> MockAPI:
    return MockAPI()


@pytest.fixture
def make_transport():
    """Factory returning an :class:`HttpTransport` bound to a mock handler."""

    def _make(handler, *, max_retries: int = 2, backoff: float = 0.0) -> HttpTransport:
        return HttpTransport(
            transport=httpx.MockTransport(handler),
            max_retries=max_retries,
            backoff=backoff,
        )

    return _make


class ScriptedManager:
    """A :class:`ProviderManager` stand-in for agent-layer tests.

    Returns either scripted :class:`ChatResponse`s (popped in order) or the
    result of a ``handler(request)`` callable (which may be async). Every
    request is recorded in ``self.requests`` for assertions.
    """

    def __init__(
        self,
        handler: Callable[[Any], Any] | None = None,
        responses: list[ChatResponse] | None = None,
    ) -> None:
        if handler is None and responses is None:
            raise ValueError("ScriptedManager needs a handler or responses")
        self.handler = handler
        self.responses = list(responses or [])
        self.requests: list[Any] = []

    async def chat(self, request: Any) -> ChatResponse:
        self.requests.append(request)
        if self.handler is not None:
            result = self.handler(request)
        else:
            result = self.responses.pop(0)
        if inspect.isawaitable(result):
            result = await result
        return result


@pytest.fixture
def scripted_manager():
    """Factory for :class:`ScriptedManager` instances."""
    return ScriptedManager


@pytest.fixture
def chat_response():
    """Factory for scripted :class:`ChatResponse` objects."""
    return make_response


def make_response(
    content: str = "",
    *,
    provider: str = "scripted",
    model: str = "scripted-model",
    tool_calls: list | None = None,
) -> ChatResponse:
    """Construct a :class:`ChatResponse` for scripted managers."""
    return ChatResponse(
        provider=provider,
        model=model,
        content=content,
        finish_reason="tool_calls" if tool_calls else "stop",
        tool_calls=tool_calls,
    )
