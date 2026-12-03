"""Common provider interface.

Every provider exposes the same four operations so the rest of Nexus never
needs to know which vendor is behind it:

- :meth:`list_models`   - discover available models,
- :meth:`chat`          - single (non-streaming) completion,
- :meth:`stream_chat`   - streamed completion as :class:`StreamEvent`s,
- :meth:`test_connection` - health check returning a human-readable result.
"""

from __future__ import annotations

import logging
import time
from abc import ABC, abstractmethod
from typing import AsyncIterator

from ..errors import ProviderError
from ..schemas import (
    ChatRequest,
    ChatResponse,
    ModelInfo,
    ProviderTestResult,
    StreamEvent,
)
from ..transport import HttpTransport
from ..registry import ProviderConfig


class BaseProvider(ABC):
    """Abstract base class for all AI providers."""

    def __init__(
        self,
        config: ProviderConfig,
        api_key: str | None,
        transport: HttpTransport,
        logger: logging.Logger | None = None,
    ) -> None:
        self.config = config
        self.api_key = api_key
        self.transport = transport
        self.logger = logger or logging.getLogger(f"nexus.llm.{config.id}")

    # -- identity ---------------------------------------------------------
    @property
    def id(self) -> str:
        return self.config.id

    @property
    def label(self) -> str:
        return self.config.label

    @property
    def base_url(self) -> str:
        return self.config.base_url

    @property
    def default_model(self) -> str | None:
        return self.config.default_model

    @property
    def capabilities(self) -> list[str]:
        return list(self.config.capabilities)

    def has_api_key(self) -> bool:
        return bool(self.api_key)

    # -- required operations ---------------------------------------------
    @abstractmethod
    async def list_models(self) -> list[ModelInfo]:
        """Return the models available from this provider."""

    @abstractmethod
    async def chat(self, request: ChatRequest) -> ChatResponse:
        """Run a non-streaming completion."""

    @abstractmethod
    def stream_chat(self, request: ChatRequest) -> AsyncIterator[StreamEvent]:
        """Run a streaming completion."""

    # -- shared helper ----------------------------------------------------
    async def test_connection(self) -> ProviderTestResult:
        """Health check: attempt model discovery and report the outcome."""
        started = time.perf_counter()
        try:
            models = await self.list_models()
        except ProviderError as exc:
            return ProviderTestResult(
                provider=self.id,
                ok=False,
                message=exc.message,
                latency_ms=round((time.perf_counter() - started) * 1000, 1),
            )
        return ProviderTestResult(
            provider=self.id,
            ok=True,
            message=f"Connected. {len(models)} model(s) available.",
            latency_ms=round((time.perf_counter() - started) * 1000, 1),
            models=[m.id for m in models][:100],
        )
