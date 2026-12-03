"""Provider configuration: schema, defaults and file loading.

Provider *definitions* (non-secret: id, endpoint, model, capabilities) live in
``config/providers.json`` and are safe to commit. API keys are NEVER stored
there - each provider references an environment variable name
(``api_key_env``) and the key is resolved from the environment at runtime.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

logger = logging.getLogger("nexus.llm.registry")


class ProviderConfig(BaseModel):
    id: str
    label: str
    type: Literal["openai", "ollama"] = "openai"
    base_url: str = ""
    api_key_env: str | None = None
    enabled: bool = True
    default_model: str | None = None
    capabilities: list[str] = Field(default_factory=lambda: ["chat", "stream", "models"])
    extra_headers: dict[str, str] = Field(default_factory=dict)
    request_timeout: float | None = None


class TaskModel(BaseModel):
    provider: str
    model: str | None = None


class ProviderSettings(BaseModel):
    default_provider: str | None = None
    task_models: dict[str, TaskModel] = Field(default_factory=dict)
    providers: list[ProviderConfig] = Field(default_factory=list)


DEFAULT_SETTINGS: dict = {
    "default_provider": "ollama",
    "task_models": {
        "default": {"provider": "ollama", "model": "qwen3:0.6b"},
        "fast": {"provider": "ollama", "model": "qwen3:0.6b"},
        "reasoning": {"provider": "ollama", "model": "qwen3.5:4b"},
        "coding": {"provider": "ollama", "model": "qwen2.5-coder:3b"},
    },
    "providers": [
        {
            "id": "ollama",
            "label": "Ollama (local)",
            "type": "ollama",
            "base_url": "http://127.0.0.1:11434",
            "api_key_env": None,
            "enabled": True,
            "default_model": "qwen3:0.6b",
            "capabilities": ["chat", "stream", "models", "tools"],
        },
        {
            "id": "groq",
            "label": "Groq",
            "type": "openai",
            "base_url": "https://api.groq.com/openai/v1",
            "api_key_env": "GROQ_API_KEY",
            "enabled": True,
            "default_model": None,
            "capabilities": ["chat", "stream", "models", "tools"],
        },
        {
            "id": "openrouter",
            "label": "OpenRouter",
            "type": "openai",
            "base_url": "https://openrouter.ai/api/v1",
            "api_key_env": "OPENROUTER_API_KEY",
            "enabled": True,
            "default_model": None,
            "capabilities": ["chat", "stream", "models", "tools"],
            "extra_headers": {
                "HTTP-Referer": "https://localhost/nexus",
                "X-Title": "Nexus",
            },
        },
        {
            "id": "freellm",
            "label": "FreeLLM",
            "type": "openai",
            "base_url": "",
            "api_key_env": "FREELM_API_KEY",
            "enabled": False,
            "default_model": None,
            "capabilities": ["chat", "stream", "models"],
        },
        {
            "id": "custom",
            "label": "Custom (OpenAI-compatible)",
            "type": "openai",
            "base_url": "",
            "api_key_env": "CUSTOM_API_KEY",
            "enabled": False,
            "default_model": None,
            "capabilities": ["chat", "stream", "models"],
        },
    ],
}


def default_settings() -> ProviderSettings:
    return ProviderSettings.model_validate(DEFAULT_SETTINGS)


def load_provider_settings(path: Path) -> ProviderSettings:
    """Load provider settings from *path*, creating a default file if missing."""
    if not path.exists():
        settings = default_settings()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(DEFAULT_SETTINGS, indent=2) + "\n", encoding="utf-8"
            )
            logger.info("Created default provider config at %s", path)
        except OSError as exc:  # pragma: no cover - disk/permission issue
            logger.warning("Could not write provider config %s: %s", path, exc)
        return settings

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return ProviderSettings.model_validate(raw)
    except (OSError, ValueError) as exc:
        logger.error("Invalid provider config %s (%s); using defaults", path, exc)
        return default_settings()


def save_provider_settings(path: Path, settings: ProviderSettings) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(settings.model_dump(exclude_none=True), indent=2) + "\n",
        encoding="utf-8",
    )
