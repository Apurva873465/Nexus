"""Application configuration management for the Nexus backend.

Loads settings from environment variables and the project ``.env`` file,
validates them, and exposes a cached :class:`Settings` instance.

Environment variable names map directly to field names (case-insensitive),
e.g. ``NEXUS_PORT`` -> ``nexus_port``.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, PrivateAttr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from core.security import SecretCipher

# nexus_backend/ -> backend/ -> app/ -> <project root>
_PACKAGE_DIR = Path(__file__).resolve().parent
_PROJECT_ROOT = _PACKAGE_DIR.parents[2]

_VALID_LOG_LEVELS = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG", "NOTSET"}


class Settings(BaseSettings):
    """Strongly-typed application settings."""

    model_config = SettingsConfigDict(
        env_file=str(_PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Nexus"
    nexus_env: str = "development"
    nexus_host: str = "127.0.0.1"
    nexus_port: int = 8765
    nexus_log_level: str = "INFO"
    nexus_api_prefix: str = "/api"

    # Absolute path to the project root (everything lives under here).
    nexus_root: Path = Field(default_factory=lambda: _PROJECT_ROOT)

    # Optional explicit database location; derived from the root when unset.
    nexus_db_path: Path | None = None

    # Comma-separated list of allowed browser origins for the desktop UI.
    # Includes the Vite dev server and the Tauri production webview origins.
    nexus_cors_origins: str = (
        "http://localhost:1420,http://127.0.0.1:1420,"
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://tauri.localhost,https://tauri.localhost"
    )

    # --- AI providers ---------------------------------------------------
    # Non-secret endpoint overrides (blank = use the value in providers.json).
    freelm_api_base: str = ""
    groq_api_base: str = "https://api.groq.com/openai/v1"
    openrouter_api_base: str = "https://openrouter.ai/api/v1"
    ollama_api_base: str = "http://127.0.0.1:11434"
    custom_api_base: str = ""

    # API keys. Blank means "not configured"; never logged or persisted to
    # the non-secret providers.json.
    freelm_api_key: str = ""
    groq_api_key: str = ""
    openrouter_api_key: str = ""
    custom_api_key: str = ""

    # Default model overrides (blank = keep the providers.json value).
    ollama_default_model: str = ""
    custom_default_model: str = ""

    # Default provider/model selection.
    nexus_default_provider: str = ""
    nexus_default_model: str = ""

    # LLM engine tuning.
    nexus_llm_timeout: float = 60.0
    nexus_llm_max_retries: int = 2

    # Agent engine tuning.
    nexus_agent_timeout: float = 300.0
    nexus_agent_max_steps: int = 8
    nexus_agent_max_tool_calls: int = 20

    # Skills engine (Phase 4).
    nexus_skills_enabled: bool = True
    nexus_skills_allow_code: bool = False
    nexus_skills_max: int = 3
    nexus_skills_min_score: float = 3.0

    # Tool execution & permissions (Phase 5).
    # Mode: guard (ask only for risky calls) | auto | read_only | ask | deny.
    nexus_permission_mode: str = "guard"
    nexus_permission_auto_approve_max: str = "MODERATE"
    nexus_permission_denied_tools: str = ""
    nexus_permission_allowed_tools: str = ""
    nexus_permission_approval_timeout: float = 120.0

    nexus_tool_timeout: float = 60.0
    nexus_command_timeout: float = 60.0
    nexus_python_timeout: float = 60.0
    nexus_browser_timeout: float = 30.0
    nexus_desktop_timeout: float = 30.0
    nexus_max_output_bytes: int = 200_000
    nexus_max_processes: int = 16

    # Feature switches for the machine-touching tool families.
    nexus_exec_enabled: bool = True
    nexus_automation_enabled: bool = True
    nexus_browser_headless: bool = True
    # Browser/desktop automation (Phase 8).
    nexus_automation_max_history: int = 200

    # Video & media studio (Phase 6).
    nexus_media_enabled: bool = True
    nexus_comfyui_url: str = ""
    nexus_default_tts_voice: str = ""

    # Image generation & editing studio (Phase 7).
    nexus_image_enabled: bool = True
    nexus_image_generation_url: str = ""
    nexus_image_default_provider: str = ""

    # Document & productivity studio (Phase 9).
    nexus_document_enabled: bool = True

    # Memory & project intelligence (Phase 10).
    nexus_memory_enabled: bool = True
    # Optional explicit memory database location; derived from the root when unset.
    nexus_memory_db_path: Path | None = None
    nexus_memory_max_context: int = 8
    nexus_memory_default_method: str = "keyword"

    # Backup & restore (Phase 12).
    nexus_backup_enabled: bool = True
    # Optional explicit backup directory; derived from the root when unset.
    nexus_backup_dir: Path | None = None
    # Retention: keep only the newest N archives when creating a new one.
    nexus_backup_max_archives: int = 20

    # At-rest encryption of provider API keys (Phase 12 security).
    # Optional explicit encryption-key location; derived from the root when unset.
    nexus_secrets_key_path: Path | None = None

    # Advanced autonomous agent (Phase 13).
    # Master switch for the multi-agent / workflow / scheduler subsystem.
    nexus_autonomy_enabled: bool = True
    # How often the workflow scheduler checks for due runs (seconds).
    nexus_workflow_tick_seconds: float = 5.0
    # Maximum specialist delegations derived from a single request.
    nexus_autonomy_max_delegations: int = 4
    # Optional persisted job/schedule stores (blank = <root>/database/...).
    nexus_jobs_path: Path | None = None
    nexus_schedules_path: Path | None = None
    # Optional local catalog of installable skills (blank = <root>/skill_catalog).
    nexus_skill_catalog_dir: Path | None = None
    # Optional plugin directory (blank = <root>/plugins).
    nexus_plugins_dir: Path | None = None
    # Plugin ecosystem — OFF by default; loading a plugin executes its code.
    nexus_plugins_enabled: bool = False
    # Optional remote access — OFF by default and loopback-only unless set.
    nexus_remote_access_enabled: bool = False
    nexus_remote_access_token: str = ""
    nexus_remote_host: str = "127.0.0.1"
    nexus_remote_port: int = 0

    # Memoised secret cipher (built lazily on first use).
    _secrets_cipher_cache: SecretCipher | None = PrivateAttr(default=None)

    @field_validator("nexus_log_level")
    @classmethod
    def _normalise_log_level(cls, value: str) -> str:
        value = value.strip().upper()
        if value not in _VALID_LOG_LEVELS:
            raise ValueError(
                f"Invalid log level '{value}'. Allowed: {sorted(_VALID_LOG_LEVELS)}"
            )
        return value

    @field_validator("nexus_permission_mode")
    @classmethod
    def _normalise_permission_mode(cls, value: str) -> str:
        mode = value.strip().lower()
        allowed = {"guard", "auto", "read_only", "ask", "deny"}
        if mode not in allowed:
            raise ValueError(
                f"Invalid permission mode '{value}'. Allowed: {sorted(allowed)}"
            )
        return mode

    @field_validator("nexus_api_prefix")
    @classmethod
    def _normalise_prefix(cls, value: str) -> str:
        value = "/" + value.strip().strip("/")
        return value if value != "/" else ""

    @field_validator("nexus_memory_default_method")
    @classmethod
    def _normalise_memory_method(cls, value: str) -> str:
        method = value.strip().lower()
        if method not in {"keyword", "vector"}:
            raise ValueError(
                f"Invalid memory retrieval method '{value}'. Allowed: ['keyword', 'vector']"
            )
        return method

    @property
    def db_path(self) -> Path:
        """Resolved SQLite database file location."""
        if self.nexus_db_path is not None:
            return Path(self.nexus_db_path)
        return self.nexus_root / "database" / "nexus.sqlite3"

    @property
    def memory_db_path(self) -> Path:
        """Resolved memory database file location (Phase 10)."""
        if self.nexus_memory_db_path is not None:
            return Path(self.nexus_memory_db_path)
        return self.nexus_root / "database" / "memory.sqlite3"

    @property
    def backup_dir(self) -> Path:
        """Resolved backup archive directory (Phase 12)."""
        if self.nexus_backup_dir is not None:
            return Path(self.nexus_backup_dir)
        return self.nexus_root / "backups"

    @property
    def secrets_key_path(self) -> Path:
        """Resolved at-rest encryption key file (git-ignored ``*.key``)."""
        if self.nexus_secrets_key_path is not None:
            return Path(self.nexus_secrets_key_path)
        return self.nexus_root / "database" / "secret.key"

    @property
    def secrets_cipher(self) -> SecretCipher:
        """Lazily-built cipher used to protect persisted provider API keys."""
        if self._secrets_cipher_cache is None:
            self._secrets_cipher_cache = SecretCipher.from_key_file(self.secrets_key_path)
        return self._secrets_cipher_cache

    @property
    def skill_catalog_dir(self) -> Path:
        """Resolved local skill-marketplace catalog directory (Phase 13)."""
        if self.nexus_skill_catalog_dir is not None:
            return Path(self.nexus_skill_catalog_dir)
        return self.nexus_root / "skill_catalog"

    @property
    def plugins_dir(self) -> Path:
        """Resolved plugin directory for the optional plugin ecosystem (Phase 13)."""
        if self.nexus_plugins_dir is not None:
            return Path(self.nexus_plugins_dir)
        return self.nexus_root / "plugins"

    @property
    def jobs_path(self) -> Path:
        """Resolved persisted background-job store (Phase 13)."""
        if self.nexus_jobs_path is not None:
            return Path(self.nexus_jobs_path)
        return self.nexus_root / "database" / "autonomy_jobs.json"

    @property
    def schedules_path(self) -> Path:
        """Resolved persisted workflow-schedule store (Phase 13)."""
        if self.nexus_schedules_path is not None:
            return Path(self.nexus_schedules_path)
        return self.nexus_root / "database" / "autonomy_schedules.json"

    @property
    def cors_origins(self) -> list[str]:
        """CORS origins parsed from the comma-separated setting."""
        return [o.strip() for o in self.nexus_cors_origins.split(",") if o.strip()]

    @property
    def permission_denied_tools(self) -> list[str]:
        """Tool names always denied by policy (parsed from the setting)."""
        return [t.strip() for t in self.nexus_permission_denied_tools.split(",") if t.strip()]

    @property
    def permission_allowed_tools(self) -> list[str] | None:
        """Restrictive allow-list of tool names (None = all tools allowed)."""
        names = [t.strip() for t in self.nexus_permission_allowed_tools.split(",") if t.strip()]
        return names or None

    @property
    def is_development(self) -> bool:
        return self.nexus_env.lower() in {"development", "dev", "local"}

    @property
    def provider_settings_path(self) -> Path:
        """Location of the non-secret provider configuration file."""
        return self.nexus_root / "config" / "providers.json"

    @property
    def provider_api_keys(self) -> dict[str, str]:
        """Non-empty API keys keyed by provider id.

        Values stored encrypted at rest (see :mod:`core.security`) are decrypted
        transparently; legacy plaintext values pass through unchanged.
        """
        candidates = {
            "freellm": self.freelm_api_key,
            "groq": self.groq_api_key,
            "openrouter": self.openrouter_api_key,
            "custom": self.custom_api_key,
        }
        keys: dict[str, str] = {}
        for provider_id, raw in candidates.items():
            value = raw.strip()
            if not value:
                continue
            if SecretCipher.is_encrypted(value):
                value = self.secrets_cipher.decrypt(value)
            keys[provider_id] = value
        return keys

    @property
    def provider_base_urls(self) -> dict[str, str]:
        """Non-empty endpoint overrides keyed by provider id."""
        candidates = {
            "freellm": self.freelm_api_base,
            "groq": self.groq_api_base,
            "openrouter": self.openrouter_api_base,
            "ollama": self.ollama_api_base,
            "custom": self.custom_api_base,
        }
        return {pid: url.strip() for pid, url in candidates.items() if url.strip()}

    def validate_environment(self) -> list[str]:
        """Return a list of environment problems (empty means healthy)."""
        problems: list[str] = []
        root = self.nexus_root
        if not root.exists():
            problems.append(f"Project root does not exist: {root}")
            return problems

        for name in ("config", "logs", "database", "outputs", "models", "projects"):
            candidate = root / name
            if not candidate.exists():
                problems.append(f"Missing required directory: {candidate}")

        db_dir = self.db_path.parent
        if not db_dir.exists():
            problems.append(f"Database directory does not exist: {db_dir}")

        return problems


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return the cached application settings instance."""
    return Settings()
