"""Centralised logging for the Nexus backend.

Configures a single ``nexus`` logger with a console handler and a rotating
file handler (``logs/nexus.log``). A redaction filter removes anything that
looks like an API key or bearer token before it reaches any handler.
"""

from __future__ import annotations

import logging
import re
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from .config_manager import Settings

LOGGER_NAME = "nexus"
_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"

# Patterns that must never appear in logs. Each match is fully redacted.
_SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{8,}"),                     # OpenAI-style keys
    re.compile(r"gsk_[A-Za-z0-9]{8,}"),                    # Groq keys
    re.compile(r"sk-or-[A-Za-z0-9\-_]{8,}"),               # OpenRouter keys
    re.compile(r"(?i)bearer\s+[A-Za-z0-9\-_.]{8,}"),       # Bearer tokens
    re.compile(r"(?i)api[_-]?key\s*[=:]\s*[\"']?[A-Za-z0-9\-_]{8,}"),  # key=...
]

_REDACTED = "***REDACTED***"


def _redact(text: str) -> str:
    """Return *text* with any detected secrets replaced."""
    for pattern in _SECRET_PATTERNS:
        text = pattern.sub(_REDACTED, text)
    return text


class RedactionFilter(logging.Filter):
    """Rewrites log records so secrets never reach a handler."""

    def filter(self, record: logging.LogRecord) -> bool:  # noqa: A003
        try:
            message = record.getMessage()
        except Exception:  # pragma: no cover - defensive
            return True
        redacted = _redact(message)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


def setup_logging(settings: Settings, *, force: bool = False) -> logging.Logger:
    """Configure and return the root Nexus logger.

    Idempotent: repeated calls are ignored unless ``force`` is true, in which
    case existing handlers are closed and rebuilt.
    """
    logger = logging.getLogger(LOGGER_NAME)
    logger.setLevel(settings.nexus_log_level)
    logger.propagate = False

    if logger.handlers and not force:
        return logger

    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()

    formatter = logging.Formatter(_LOG_FORMAT)
    redaction = RedactionFilter()

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    console.addFilter(redaction)
    logger.addHandler(console)

    try:
        log_dir = settings.nexus_root / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        file_handler = RotatingFileHandler(
            log_dir / "nexus.log",
            maxBytes=2_000_000,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        file_handler.addFilter(redaction)
        logger.addHandler(file_handler)
    except OSError as exc:  # pragma: no cover - disk/permission issue
        logger.warning("Could not create file log handler: %s", exc)

    return logger


def get_logger(name: str | None = None) -> logging.Logger:
    """Return a child of the Nexus logger for a module/component name."""
    return logging.getLogger(f"{LOGGER_NAME}.{name}" if name else LOGGER_NAME)
