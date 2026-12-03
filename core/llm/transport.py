"""HTTP transport with timeout, retry, backoff and rate-limit handling.

A thin async wrapper around ``httpx`` that:
- applies configurable timeouts,
- retries retryable failures (429, 5xx, timeouts, connection errors) with
  exponential backoff,
- honours ``Retry-After`` on 429 responses,
- maps HTTP failures to the provider error hierarchy,
- never logs credentials.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, AsyncIterator

import httpx

from .errors import (
    ProviderAuthError,
    ProviderConnectionError,
    ProviderError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)


def _parse_retry_after(response: httpx.Response) -> float | None:
    value = response.headers.get("retry-after")
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        return None


def _error_message(response: httpx.Response) -> str:
    text = response.text or ""
    text = text.strip().replace("\n", " ")
    if len(text) > 300:
        text = text[:300] + "..."
    return text or response.reason_phrase


def _map_client_error(response: httpx.Response, provider: str | None) -> ProviderError:
    message = _error_message(response)
    if response.status_code in (401, 403):
        return ProviderAuthError(
            f"Authentication failed ({response.status_code}): {message}",
            provider=provider,
            status_code=response.status_code,
        )
    return ProviderError(
        f"Provider returned {response.status_code}: {message}",
        provider=provider,
        status_code=response.status_code,
    )


class HttpTransport:
    """Async HTTP client with retry semantics shared by all providers."""

    def __init__(
        self,
        *,
        timeout: float = 60.0,
        connect_timeout: float = 10.0,
        max_retries: int = 2,
        backoff: float = 0.5,
        logger: logging.Logger | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.max_retries = max(0, max_retries)
        self.backoff = max(0.0, backoff)
        self.logger = logger or logging.getLogger("nexus.llm.transport")
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(timeout, connect=connect_timeout),
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    # -- internals --------------------------------------------------------
    def _sleep_seconds(self, attempt: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return retry_after
        return self.backoff * (2**attempt)

    def _log_retry(self, attempt: int, exc: ProviderError, provider: str | None) -> None:
        self.logger.warning(
            "Attempt %d/%d failed for provider '%s': %s",
            attempt + 1,
            self.max_retries + 1,
            provider or "?",
            exc.message,
        )

    # -- public API -------------------------------------------------------
    async def request_json(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        json: Any | None = None,
        params: dict[str, Any] | None = None,
        provider: str | None = None,
    ) -> Any:
        """Perform a request and return parsed JSON, with retries."""
        for attempt in range(self.max_retries + 1):
            retry_after: float | None = None
            try:
                response = await self._client.request(
                    method, url, headers=headers, json=json, params=params
                )
            except httpx.TimeoutException as exc:
                error: ProviderError = ProviderTimeoutError(
                    f"Request timed out: {exc}", provider=provider
                )
            except httpx.HTTPError as exc:
                error = ProviderConnectionError(
                    f"Connection failed: {exc}", provider=provider
                )
            else:
                if response.status_code == 429:
                    retry_after = _parse_retry_after(response)
                    error = ProviderRateLimitError(
                        f"Rate limited by provider (HTTP 429): {_error_message(response)}",
                        provider=provider,
                        status_code=429,
                    )
                elif 500 <= response.status_code < 600:
                    error = ProviderError(
                        f"Provider server error {response.status_code}: {_error_message(response)}",
                        provider=provider,
                        status_code=response.status_code,
                        retryable=True,
                    )
                elif response.status_code >= 400:
                    raise _map_client_error(response, provider)
                else:
                    try:
                        return response.json()
                    except ValueError as exc:
                        raise ProviderError(
                            f"Invalid JSON response: {exc}", provider=provider
                        ) from exc

            self._log_retry(attempt, error, provider)
            if attempt < self.max_retries:
                await asyncio.sleep(self._sleep_seconds(attempt, retry_after))
                continue
            raise error

        raise ProviderError("Request failed", provider=provider)  # pragma: no cover

    async def stream(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        json: Any | None = None,
        provider: str | None = None,
    ) -> AsyncIterator[str]:
        """Stream response lines, with retries only before the body starts."""
        for attempt in range(self.max_retries + 1):
            retry_after: float | None = None
            try:
                request = self._client.build_request(
                    method, url, headers=headers, json=json
                )
                response = await self._client.send(request, stream=True)
            except httpx.TimeoutException as exc:
                error: ProviderError = ProviderTimeoutError(
                    f"Request timed out: {exc}", provider=provider
                )
            except httpx.HTTPError as exc:
                error = ProviderConnectionError(
                    f"Connection failed: {exc}", provider=provider
                )
            else:
                if response.status_code == 429:
                    retry_after = _parse_retry_after(response)
                    await response.aread()
                    message = _error_message(response)
                    await response.aclose()
                    error = ProviderRateLimitError(
                        f"Rate limited by provider (HTTP 429): {message}",
                        provider=provider,
                        status_code=429,
                    )
                elif 500 <= response.status_code < 600:
                    await response.aread()
                    message = _error_message(response)
                    await response.aclose()
                    error = ProviderError(
                        f"Provider server error {response.status_code}: {message}",
                        provider=provider,
                        status_code=response.status_code,
                        retryable=True,
                    )
                elif response.status_code >= 400:
                    await response.aread()
                    await response.aclose()
                    raise _map_client_error(response, provider)
                else:
                    try:
                        async for line in response.aiter_lines():
                            yield line
                    finally:
                        await response.aclose()
                    return

            self._log_retry(attempt, error, provider)
            if attempt < self.max_retries:
                await asyncio.sleep(self._sleep_seconds(attempt, retry_after))
                continue
            raise error
