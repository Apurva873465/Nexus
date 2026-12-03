"""Provider management routes.

Exposes the multi-provider AI engine to the desktop UI: listing providers and
their status, connection testing, model discovery, API-key management,
default provider/model selection and per-task model mapping.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Body, Query, Request

from core.llm.schemas import ModelInfo, ProviderInfo, ProviderTestResult
from core.security import SecretCipherError

router = APIRouter(prefix="/providers", tags=["providers"])

# provider id -> environment variable that holds its secret.
_KEY_ENV = {
    "freellm": "FREELM_API_KEY",
    "groq": "GROQ_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "custom": "CUSTOM_API_KEY",
}


def _manager(request: Request):
    return request.app.state.provider_manager


def _upsert_env_value(path: Path, key: str, value: str) -> None:
    """Set ``KEY=value`` in a dotenv file, preserving other lines."""
    lines: list[str] = []
    found = False
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and "=" in stripped:
                name = stripped.split("=", 1)[0].strip()
                if name.upper() == key.upper():
                    lines.append(f"{key}={value}")
                    found = True
                    continue
            lines.append(line)
    if not found:
        lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _remove_env_value(path: Path, key: str) -> None:
    """Delete ``KEY=...`` from a dotenv file, preserving other lines."""
    if not path.exists():
        return
    kept = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            if stripped.split("=", 1)[0].strip().upper() == key.upper():
                continue
        kept.append(line)
    path.write_text("\n".join(kept) + "\n", encoding="utf-8")


def _persist_api_key(request: Request, env_name: str, api_key: str) -> None:
    """Store (encrypted) or clear a provider's key in the git-ignored ``.env``."""
    env_path = request.app.state.settings.nexus_root / ".env"
    try:
        if api_key:
            cipher = request.app.state.settings.secrets_cipher
            _upsert_env_value(env_path, env_name, cipher.encrypt(api_key))
        else:
            _remove_env_value(env_path, env_name)
    except (OSError, SecretCipherError):  # pragma: no cover - disk/crypto issue
        pass


@router.get("", response_model=list[ProviderInfo])
async def list_providers(request: Request) -> list[ProviderInfo]:
    """List every configured provider and its current status."""
    return _manager(request).list_provider_info()


@router.get("/tasks", response_model=dict)
async def list_task_models(request: Request) -> dict:
    """Show the per-task provider/model routing table."""
    return _manager(request).list_task_models()


@router.get("/models", response_model=list[ModelInfo])
async def list_all_models(
    request: Request,
    provider: str | None = Query(default=None, description="Limit to one provider id"),
) -> list[ModelInfo]:
    """Discover models. With ``provider`` set, only that provider is queried;
    otherwise every enabled provider is tried and failures are skipped."""
    manager = _manager(request)
    if provider:
        return await manager.list_models(provider)

    models: list[ModelInfo] = []
    for info in manager.list_provider_info():
        if not info.enabled:
            continue
        try:
            models.extend(await manager.list_models(info.id))
        except Exception:  # noqa: BLE001 - best-effort aggregation
            continue
    return models


@router.get("/{provider_id}", response_model=ProviderInfo)
async def get_provider(provider_id: str, request: Request) -> ProviderInfo:
    """Get a single provider's details."""
    return _manager(request).get_info(provider_id)


@router.post("/{provider_id}/test", response_model=ProviderTestResult)
async def test_provider(provider_id: str, request: Request) -> ProviderTestResult:
    """Run a live connection test (model discovery) against a provider."""
    return await _manager(request).test_provider(provider_id)


@router.get("/{provider_id}/models", response_model=list[ModelInfo])
async def list_models(provider_id: str, request: Request) -> list[ModelInfo]:
    """Discover the models offered by a single provider."""
    return await _manager(request).list_models(provider_id)


@router.put("/{provider_id}/key", response_model=ProviderInfo)
async def set_api_key(
    provider_id: str,
    request: Request,
    api_key: str = Body(..., embed=True, description="The provider API key"),
) -> ProviderInfo:
    """Store an API key. Kept in memory and persisted to the git-ignored
    ``.env`` as an encrypted token (never to providers.json)."""
    manager = _manager(request)
    info = manager.set_api_key(provider_id, api_key)
    env_name = _KEY_ENV.get(provider_id)
    if env_name:
        _persist_api_key(request, env_name, (api_key or "").strip())
    return info


@router.delete("/{provider_id}/key", response_model=ProviderInfo)
async def clear_api_key(provider_id: str, request: Request) -> ProviderInfo:
    """Remove the API key for a provider (in memory and from ``.env``)."""
    info = _manager(request).set_api_key(provider_id, None)
    env_name = _KEY_ENV.get(provider_id)
    if env_name:
        _persist_api_key(request, env_name, "")
    return info


@router.put("/default", response_model=ProviderInfo)
async def set_default_provider(
    request: Request,
    provider: str = Body(..., embed=True, description="Provider id to use by default"),
) -> ProviderInfo:
    """Switch the default provider (persisted to providers.json)."""
    return _manager(request).set_default_provider(provider)


@router.put("/{provider_id}/model", response_model=ProviderInfo)
async def set_default_model(
    provider_id: str,
    request: Request,
    model: str = Body(..., embed=True, description="Default model id for this provider"),
) -> ProviderInfo:
    """Set a provider's default model (persisted to providers.json)."""
    return _manager(request).set_default_model(provider_id, model)
