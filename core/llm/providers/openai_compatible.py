"""OpenAI-compatible provider.

Works with any service exposing the OpenAI Chat Completions API: Groq,
OpenRouter, FreeLLM, a custom endpoint, or a local server. Ollama reuses this
class (see :mod:`core.llm.providers.ollama`).
"""

from __future__ import annotations

import json
import time
from typing import Any, AsyncIterator

from ..errors import ProviderError
from ..schemas import (
    ChatRequest,
    ChatResponse,
    ModelInfo,
    StreamEvent,
    ToolCall,
    ToolCallFunction,
    Usage,
)
from .base import BaseProvider


class OpenAICompatibleProvider(BaseProvider):
    """Provider for the OpenAI Chat Completions API shape."""

    # -- URLs -------------------------------------------------------------
    def _chat_url(self) -> str:
        return f"{self.base_url.rstrip('/')}/chat/completions"

    def _models_url(self) -> str:
        return f"{self.base_url.rstrip('/')}/models"

    # -- request construction --------------------------------------------
    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        headers.update(self.config.extra_headers)
        return headers

    def _resolve_model(self, request: ChatRequest) -> str:
        model = request.model or self.default_model
        if not model:
            raise ProviderError(
                f"No model specified for provider '{self.id}' and no default is set.",
                provider=self.id,
            )
        return model

    def _payload(self, request: ChatRequest, *, stream: bool) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self._resolve_model(request),
            "messages": [self._dump_message(m) for m in request.messages],
            "stream": stream,
        }
        if request.temperature is not None:
            payload["temperature"] = request.temperature
        if request.max_tokens is not None:
            payload["max_tokens"] = request.max_tokens
        if request.tools:
            payload["tools"] = request.tools
        if request.tool_choice is not None:
            payload["tool_choice"] = request.tool_choice
        if request.extra:
            payload.update(request.extra)
        return payload

    @staticmethod
    def _dump_message(message) -> dict[str, Any]:
        """Serialize a message, keeping tool-call fields only when present."""
        data = message.model_dump(exclude_none=True)
        # ``content`` is required by most providers even for tool-call replies.
        data.setdefault("content", "")
        return data

    @staticmethod
    def _parse_tool_calls(raw: Any) -> list[ToolCall] | None:
        if not raw:
            return None
        calls: list[ToolCall] = []
        for index, item in enumerate(raw):
            function = item.get("function") or {}
            arguments = function.get("arguments", "")
            if not isinstance(arguments, str):
                arguments = json.dumps(arguments)
            calls.append(
                ToolCall(
                    id=item.get("id") or f"call_{index}",
                    type=item.get("type", "function"),
                    function=ToolCallFunction(
                        name=function.get("name", ""), arguments=arguments
                    ),
                )
            )
        return calls or None

    # -- operations -------------------------------------------------------
    async def list_models(self) -> list[ModelInfo]:
        data = await self.transport.request_json(
            "GET", self._models_url(), headers=self._headers(), provider=self.id
        )
        models = []
        for item in data.get("data", []) or []:
            model_id = item.get("id")
            if model_id:
                models.append(
                    ModelInfo(id=model_id, name=item.get("name", model_id), provider=self.id)
                )
        models.sort(key=lambda m: m.id)
        return models

    async def chat(self, request: ChatRequest) -> ChatResponse:
        payload = self._payload(request, stream=False)
        started = time.perf_counter()
        data = await self.transport.request_json(
            "POST", self._chat_url(), headers=self._headers(), json=payload, provider=self.id
        )
        latency = round((time.perf_counter() - started) * 1000, 1)

        choices = data.get("choices") or [{}]
        choice = choices[0]
        message = choice.get("message") or {}
        content = message.get("content") or ""
        tool_calls = self._parse_tool_calls(message.get("tool_calls"))

        usage = data.get("usage") or {}
        usage_model = None
        if usage:
            usage_model = Usage(
                prompt_tokens=usage.get("prompt_tokens"),
                completion_tokens=usage.get("completion_tokens"),
                total_tokens=usage.get("total_tokens"),
            )

        return ChatResponse(
            provider=self.id,
            model=data.get("model", payload["model"]),
            content=content,
            finish_reason=choice.get("finish_reason"),
            usage=usage_model,
            latency_ms=latency,
            tool_calls=tool_calls,
        )

    async def stream_chat(self, request: ChatRequest) -> AsyncIterator[StreamEvent]:
        payload = self._payload(request, stream=True)
        model = payload["model"]
        yield StreamEvent(type="start", provider=self.id, model=model)

        async for line in self.transport.stream(
            "POST", self._chat_url(), headers=self._headers(), json=payload, provider=self.id
        ):
            line = line.strip()
            if not line or not line.startswith("data:"):
                continue
            data = line[len("data:") :].strip()
            if data == "[DONE]":
                break
            try:
                obj = json.loads(data)
            except ValueError:
                continue
            choices = obj.get("choices") or [{}]
            delta = (choices[0].get("delta") or {}).get("content")
            if delta:
                yield StreamEvent(type="delta", content=delta, provider=self.id, model=model)

        yield StreamEvent(
            type="done", provider=self.id, model=model, finish_reason="stop"
        )
