"""Provider manager: the single entry point to the multi-provider AI engine.

The manager:
- builds one provider instance per configured provider (from ``providers.json``),
- resolves API keys from runtime overrides or environment variables,
- routes chat/stream/model requests, selecting provider + model by explicit
  choice, per-task mapping, or the configured default,
- tracks the health status of every provider (connection tests),
- can switch the default provider/model at runtime and persist the choice.

It never stores or logs secrets: keys live only in memory (or a git-ignored
``.env``) and are passed straight to the HTTP ``Authorization`` header.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator, Mapping

from .errors import ProviderError, ProviderNotFoundError
from .providers import BaseProvider, OllamaProvider, OpenAICompatibleProvider
from .registry import (
    ProviderConfig,
    ProviderSettings,
    save_provider_settings,
)
from .schemas import (
    ChatRequest,
    ChatResponse,
    ModelInfo,
    ProviderInfo,
    ProviderTestResult,
    StreamEvent,
)
from .transport import HttpTransport


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ProviderManager:
    """Owns providers and routes requests to the right one."""

    def __init__(
        self,
        settings: ProviderSettings,
        *,
        api_keys: Mapping[str, str] | None = None,
        base_url_overrides: Mapping[str, str] | None = None,
        environ: Mapping[str, str] | None = None,
        transport: HttpTransport | None = None,
        logger: logging.Logger | None = None,
        config_path: Path | None = None,
        timeout: float = 60.0,
        max_retries: int = 2,
    ) -> None:
        self.settings = settings
        self.config_path = Path(config_path) if config_path else None
        self.logger = logger or logging.getLogger("nexus.llm.manager")
        self._environ = dict(environ) if environ is not None else dict(os.environ)
        self._api_keys: dict[str, str] = {
            k: v for k, v in (api_keys or {}).items() if v
        }
        self._base_url_overrides: dict[str, str] = {
            k: v for k, v in (base_url_overrides or {}).items() if v
        }
        self._owns_transport = transport is None
        self._transport = transport or HttpTransport(
            timeout=timeout,
            max_retries=max_retries,
            logger=self.logger.getChild("transport"),
        )
        self._status: dict[str, dict[str, str | None]] = {}
        self._providers: dict[str, BaseProvider] = {}
        self._build_providers()

    # -- construction -----------------------------------------------------
    def _build_providers(self) -> None:
        for config in self.settings.providers:
            self._providers[config.id] = self._make_provider(config)

    def _make_provider(self, config: ProviderConfig) -> BaseProvider:
        effective = config
        override = self._base_url_overrides.get(config.id)
        if override:
            effective = config.model_copy(update={"base_url": override})
        factory = OllamaProvider if effective.type == "ollama" else OpenAICompatibleProvider
        return factory(
            effective,
            self._resolve_api_key(effective),
            self._transport,
            self.logger.getChild(effective.id),
        )

    def _resolve_api_key(self, config: ProviderConfig) -> str | None:
        override = self._api_keys.get(config.id)
        if override:
            return override
        if config.api_key_env:
            value = self._environ.get(config.api_key_env)
            return value or None
        return None

    # -- lookups ----------------------------------------------------------
    def _config(self, provider_id: str) -> ProviderConfig:
        for config in self.settings.providers:
            if config.id == provider_id:
                return config
        raise ProviderNotFoundError(
            f"Unknown provider '{provider_id}'.", provider=provider_id
        )

    def get_provider(self, provider_id: str, *, require_enabled: bool = True) -> BaseProvider:
        """Return the provider instance, raising for unknown/disabled ids."""
        provider = self._providers.get(provider_id)
        if provider is None:
            raise ProviderNotFoundError(
                f"Unknown provider '{provider_id}'.", provider=provider_id
            )
        if require_enabled and not provider.config.enabled:
            raise ProviderError(
                f"Provider '{provider_id}' is disabled.", provider=provider_id
            )
        return provider

    # -- selection --------------------------------------------------------
    def resolve_target(
        self,
        *,
        provider: str | None = None,
        model: str | None = None,
        task: str | None = None,
    ) -> tuple[BaseProvider, str | None]:
        """Resolve which provider + model to use for a request."""
        task_model = self.settings.task_models.get(task) if task else None
        provider_id = provider or (task_model.provider if task_model else None)
        provider_id = provider_id or self.settings.default_provider
        if not provider_id:
            raise ProviderNotFoundError(
                "No provider specified and no default provider is configured."
            )
        resolved = self.get_provider(provider_id)
        chosen_model = model
        if not chosen_model and task_model and task_model.provider == provider_id:
            chosen_model = task_model.model
        if not chosen_model:
            chosen_model = resolved.default_model
        return resolved, chosen_model

    # -- operations -------------------------------------------------------
    async def chat(self, request: ChatRequest) -> ChatResponse:
        provider, model = self.resolve_target(
            provider=request.provider, model=request.model, task=request.task
        )
        resolved = request.model_copy(update={"model": model, "stream": False})
        return await provider.chat(resolved)

    async def stream_chat(self, request: ChatRequest) -> AsyncIterator[StreamEvent]:
        provider, model = self.resolve_target(
            provider=request.provider, model=request.model, task=request.task
        )
        resolved = request.model_copy(update={"model": model, "stream": True})
        async for event in provider.stream_chat(resolved):
            yield event

    async def list_models(self, provider_id: str) -> list[ModelInfo]:
        return await self.get_provider(provider_id).list_models()

    async def test_provider(self, provider_id: str) -> ProviderTestResult:
        provider = self.get_provider(provider_id, require_enabled=False)
        if not provider.base_url:
            result = ProviderTestResult(
                provider=provider_id,
                ok=False,
                message="No base URL configured for this provider.",
            )
        else:
            result = await provider.test_connection()
        self._status[provider_id] = {
            "status": "ok" if result.ok else "error",
            "last_checked": _now(),
            "last_error": None if result.ok else result.message,
        }
        return result

    # -- introspection ----------------------------------------------------
    def get_info(self, provider_id: str) -> ProviderInfo:
        config = self._config(provider_id)
        provider = self._providers[provider_id]
        status = self._status.get(provider_id, {})
        return ProviderInfo(
            id=config.id,
            label=config.label,
            type=config.type,
            base_url=provider.base_url,
            enabled=config.enabled,
            has_api_key=provider.has_api_key(),
            is_default=config.id == self.settings.default_provider,
            default_model=config.default_model,
            capabilities=list(config.capabilities),
            status=status.get("status", "unknown"),
            last_checked=status.get("last_checked"),
            last_error=status.get("last_error"),
        )

    def list_provider_info(self) -> list[ProviderInfo]:
        return [self.get_info(config.id) for config in self.settings.providers]

    def list_task_models(self) -> dict[str, dict[str, str | None]]:
        return {
            task: {"provider": tm.provider, "model": tm.model}
            for task, tm in self.settings.task_models.items()
        }

    # -- mutation ---------------------------------------------------------
    def set_api_key(self, provider_id: str, api_key: str | None) -> ProviderInfo:
        self._config(provider_id)
        key = (api_key or "").strip()
        if key:
            self._api_keys[provider_id] = key
        else:
            self._api_keys.pop(provider_id, None)
        self._providers[provider_id].api_key = key or None
        return self.get_info(provider_id)

    def set_default_provider(self, provider_id: str) -> ProviderInfo:
        self.get_provider(provider_id)
        self.settings.default_provider = provider_id
        self._persist()
        return self.get_info(provider_id)

    def set_default_model(self, provider_id: str, model: str | None) -> ProviderInfo:
        config = self._config(provider_id)
        config.default_model = (model or "").strip() or None
        # Keep the live provider in sync (it may hold a copy with a base-url
        # override applied).
        self._providers[provider_id].config.default_model = config.default_model
        self._persist()
        return self.get_info(provider_id)

    def _persist(self) -> None:
        if not self.config_path:
            return
        try:
            save_provider_settings(self.config_path, self.settings)
        except OSError as exc:  # pragma: no cover - disk/permission issue
            self.logger.warning("Could not persist provider settings: %s", exc)

    # -- lifecycle --------------------------------------------------------
    async def aclose(self) -> None:
        if self._owns_transport:
            await self._transport.aclose()
