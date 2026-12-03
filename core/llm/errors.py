"""Provider error hierarchy.

All errors carry the provider id and (optionally) an HTTP status code, so the
API layer can map them to sensible HTTP responses without leaking secrets.
"""

from __future__ import annotations


class ProviderError(Exception):
    """Base class for all provider-related errors."""

    def __init__(
        self,
        message: str,
        *,
        provider: str | None = None,
        status_code: int | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.provider = provider
        self.status_code = status_code
        self.retryable = retryable


class ProviderAuthError(ProviderError):
    """Authentication failed (bad or missing API key)."""


class ProviderRateLimitError(ProviderError):
    """Provider returned HTTP 429."""

    def __init__(self, message: str, **kwargs) -> None:
        kwargs.setdefault("retryable", True)
        super().__init__(message, **kwargs)


class ProviderTimeoutError(ProviderError):
    """The request timed out."""

    def __init__(self, message: str, **kwargs) -> None:
        kwargs.setdefault("retryable", True)
        super().__init__(message, **kwargs)


class ProviderConnectionError(ProviderError):
    """The provider could not be reached."""

    def __init__(self, message: str, **kwargs) -> None:
        kwargs.setdefault("retryable", True)
        super().__init__(message, **kwargs)


class ProviderNotFoundError(ProviderError):
    """The requested provider id is unknown."""


class ModelNotFoundError(ProviderError):
    """The requested model does not exist for the provider."""
