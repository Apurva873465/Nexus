"""Tests for the multi-provider LLM engine (registry, providers, transport, manager)."""

from __future__ import annotations

import asyncio

import pytest

from core.llm.errors import (
    ProviderAuthError,
    ProviderError,
    ProviderNotFoundError,
)
from core.llm.manager import ProviderManager
from core.llm.providers import OllamaProvider, OpenAICompatibleProvider
from core.llm.registry import (
    ProviderConfig,
    ProviderSettings,
    TaskModel,
    default_settings,
    load_provider_settings,
    save_provider_settings,
)
from core.llm.schemas import ChatMessage, ChatRequest

USER_HELLO = [ChatMessage(role="user", content="hi")]


def _cfg(**overrides) -> ProviderConfig:
    base = dict(
        id="test",
        label="Test",
        type="openai",
        base_url="https://api.test/v1",
        default_model="m1",
    )
    base.update(overrides)
    return ProviderConfig(**base)


def _settings() -> ProviderSettings:
    return ProviderSettings(
        default_provider="test",
        task_models={"fast": TaskModel(provider="test", model="m-fast")},
        providers=[_cfg(), _cfg(id="disabled", enabled=False)],
    )


# --------------------------------------------------------------------------
# registry
# --------------------------------------------------------------------------
def test_registry_defaults_shape():
    settings = default_settings()
    assert [p.id for p in settings.providers] == [
        "ollama",
        "groq",
        "openrouter",
        "freellm",
        "custom",
    ]
    assert settings.default_provider == "ollama"
    assert settings.task_models["coding"].model == "qwen2.5-coder:3b"


def test_registry_load_creates_file(tmp_path):
    path = tmp_path / "config" / "providers.json"
    settings = load_provider_settings(path)
    assert path.exists()
    assert settings.default_provider == "ollama"


def test_registry_save_roundtrip(tmp_path):
    path = tmp_path / "providers.json"
    settings = default_settings()
    settings.default_provider = "groq"
    save_provider_settings(path, settings)
    assert load_provider_settings(path).default_provider == "groq"


# --------------------------------------------------------------------------
# OpenAI-compatible provider
# --------------------------------------------------------------------------
def test_openai_chat(make_transport, mock_api):
    provider = OpenAICompatibleProvider(_cfg(), "sk-test", make_transport(mock_api))
    response = asyncio.run(provider.chat(ChatRequest(messages=USER_HELLO)))
    assert response.content == "hello world"
    assert response.model == "m1"
    assert response.usage is not None and response.usage.total_tokens == 5
    assert provider.has_api_key()
    assert mock_api.requests[-1].headers["authorization"] == "Bearer sk-test"


def test_openai_stream(make_transport, mock_api):
    provider = OpenAICompatibleProvider(_cfg(), None, make_transport(mock_api))

    async def collect():
        return [
            event
            async for event in provider.stream_chat(ChatRequest(messages=USER_HELLO))
        ]

    events = asyncio.run(collect())
    assert events[0].type == "start"
    assert events[-1].type == "done"
    text = "".join(e.content for e in events if e.type == "delta")
    assert text == "Hello"


def test_openai_list_models(make_transport, mock_api):
    provider = OpenAICompatibleProvider(_cfg(), None, make_transport(mock_api))
    models = asyncio.run(provider.list_models())
    assert [m.id for m in models] == ["model-a", "model-b"]


# --------------------------------------------------------------------------
# Ollama provider
# --------------------------------------------------------------------------
def test_ollama_lists_native_models(make_transport, mock_api):
    provider = OllamaProvider(
        _cfg(id="ollama", type="ollama", base_url="http://127.0.0.1:11434", default_model="qwen3:0.6b"),
        None,
        make_transport(mock_api),
    )
    models = asyncio.run(provider.list_models())
    assert [m.id for m in models] == ["qwen2.5-coder:3b", "qwen3:0.6b"]
    assert models[0].size == 456
    assert mock_api.urls()[-1].endswith("/api/tags")


def test_ollama_chat_uses_v1_endpoint(make_transport, mock_api):
    provider = OllamaProvider(
        _cfg(id="ollama", type="ollama", base_url="http://127.0.0.1:11434", default_model="qwen3:0.6b"),
        None,
        make_transport(mock_api),
    )
    asyncio.run(provider.chat(ChatRequest(messages=USER_HELLO)))
    assert "/v1/chat/completions" in mock_api.urls()[-1]


# --------------------------------------------------------------------------
# transport: retry / error mapping
# --------------------------------------------------------------------------
def test_auth_error_mapping(make_transport, mock_api):
    mock_api.force_status = 401
    provider = OpenAICompatibleProvider(_cfg(), "bad", make_transport(mock_api, max_retries=0))
    with pytest.raises(ProviderAuthError):
        asyncio.run(provider.chat(ChatRequest(messages=USER_HELLO)))


def test_rate_limit_then_success(make_transport, mock_api):
    mock_api.fail_times = 1
    provider = OpenAICompatibleProvider(_cfg(), None, make_transport(mock_api, max_retries=2))
    response = asyncio.run(provider.chat(ChatRequest(messages=USER_HELLO)))
    assert response.content == "hello world"
    assert len(mock_api.requests) == 2  # 429 then success


def test_retry_exhausted_raises(make_transport, mock_api):
    mock_api.fail_times = 5
    provider = OpenAICompatibleProvider(_cfg(), None, make_transport(mock_api, max_retries=1))
    with pytest.raises(ProviderError):
        asyncio.run(provider.chat(ChatRequest(messages=USER_HELLO)))


# --------------------------------------------------------------------------
# manager
# --------------------------------------------------------------------------
def _manager(make_transport, mock_api, **kwargs) -> ProviderManager:
    params = dict(
        api_keys={"test": "k"},
        transport=make_transport(mock_api),
        environ={},
    )
    params.update(kwargs)
    return ProviderManager(_settings(), **params)


def test_manager_lists_providers(make_transport, mock_api):
    manager = _manager(make_transport, mock_api)
    infos = {i.id: i for i in manager.list_provider_info()}
    assert set(infos) == {"test", "disabled"}
    assert infos["test"].has_api_key is True
    assert infos["test"].is_default is True


def test_manager_resolves_api_key_from_env(make_transport, mock_api):
    settings = ProviderSettings(
        default_provider="groq",
        providers=[_cfg(id="groq", base_url="https://api.groq.com/openai/v1", api_key_env="GROQ_API_KEY", default_model=None)],
    )
    manager = ProviderManager(
        settings, transport=make_transport(mock_api), environ={"GROQ_API_KEY": "gsk_x"}
    )
    assert manager.get_info("groq").has_api_key is True


def test_manager_routing_default(make_transport, mock_api):
    provider, model = _manager(make_transport, mock_api).resolve_target()
    assert provider.id == "test"
    assert model == "m1"


def test_manager_routing_by_task(make_transport, mock_api):
    _, model = _manager(make_transport, mock_api).resolve_target(task="fast")
    assert model == "m-fast"


def test_manager_routing_explicit_wins(make_transport, mock_api):
    _, model = _manager(make_transport, mock_api).resolve_target(provider="test", model="custom")
    assert model == "custom"


def test_manager_unknown_provider_raises(make_transport, mock_api):
    with pytest.raises(ProviderNotFoundError):
        _manager(make_transport, mock_api).get_provider("nope")


def test_manager_disabled_provider_raises(make_transport, mock_api):
    with pytest.raises(ProviderError):
        _manager(make_transport, mock_api).get_provider("disabled")


def test_manager_chat_and_stream(make_transport, mock_api):
    manager = _manager(make_transport, mock_api)
    response = asyncio.run(manager.chat(ChatRequest(messages=USER_HELLO)))
    assert response.content == "hello world"
    assert response.provider == "test"

    async def collect():
        return [e async for e in manager.stream_chat(ChatRequest(messages=USER_HELLO))]

    events = asyncio.run(collect())
    assert any(e.type == "delta" for e in events)


def test_manager_test_provider_updates_status(make_transport, mock_api):
    manager = _manager(make_transport, mock_api)
    result = asyncio.run(manager.test_provider("test"))
    assert result.ok is True
    assert manager.get_info("test").status == "ok"


def test_manager_set_default_persists(tmp_path, make_transport, mock_api):
    path = tmp_path / "providers.json"
    manager = _manager(make_transport, mock_api, config_path=path)
    info = manager.set_default_provider("test")
    assert info.is_default is True
    assert load_provider_settings(path).default_provider == "test"


def test_manager_rejects_disabled_default(make_transport, mock_api):
    manager = _manager(make_transport, mock_api)
    with pytest.raises(ProviderError):
        manager.set_default_provider("disabled")


def test_manager_set_default_model_affects_chat(make_transport, mock_api):
    settings = ProviderSettings(
        default_provider="ollama",
        providers=[
            _cfg(
                id="ollama",
                type="ollama",
                base_url="http://127.0.0.1:11434",
                default_model="old:1",
            )
        ],
    )
    manager = ProviderManager(
        settings,
        transport=make_transport(mock_api),
        environ={},
        base_url_overrides={"ollama": "http://127.0.0.1:11435"},
    )
    manager.set_default_model("ollama", "new:2")
    response = asyncio.run(manager.chat(ChatRequest(messages=USER_HELLO)))
    assert response.model == "new:2"


def test_manager_set_api_key(make_transport, mock_api):
    manager = _manager(make_transport, mock_api)
    info = manager.set_api_key("disabled", "secret")
    assert info.has_api_key is True
    info = manager.set_api_key("disabled", None)
    assert info.has_api_key is False
