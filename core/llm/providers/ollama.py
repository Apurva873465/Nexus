"""Ollama provider.

Ollama exposes an OpenAI-compatible API at ``/v1`` (used for chat/streaming)
and a richer native API at ``/api`` (used for model discovery). This class
reuses :class:`OpenAICompatibleProvider` for chat and overrides model listing.
"""

from __future__ import annotations

from ..schemas import ModelInfo
from .openai_compatible import OpenAICompatibleProvider


class OllamaProvider(OpenAICompatibleProvider):
    # -- URLs -------------------------------------------------------------
    def _chat_base(self) -> str:
        return f"{self.base_url.rstrip('/')}/v1"

    def _chat_url(self) -> str:
        return f"{self._chat_base()}/chat/completions"

    def _models_url(self) -> str:
        # Not used: Ollama model discovery uses the native API below.
        return f"{self._chat_base()}/models"

    def _tags_url(self) -> str:
        return f"{self.base_url.rstrip('/')}/api/tags"

    # -- operations -------------------------------------------------------
    async def list_models(self) -> list[ModelInfo]:
        data = await self.transport.request_json(
            "GET", self._tags_url(), headers=self._headers(), provider=self.id
        )
        models = []
        for item in data.get("models", []) or []:
            name = item.get("name") or item.get("model")
            if name:
                models.append(
                    ModelInfo(
                        id=name,
                        name=name,
                        provider=self.id,
                        size=item.get("size"),
                        modified_at=item.get("modified_at"),
                    )
                )
        models.sort(key=lambda m: m.id)
        return models
