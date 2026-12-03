"""Optional remote access surface (Phase 13).

Remote access is **disabled by default**. This module only reports the intended
configuration and verifies an optional bearer token; it never opens a socket
itself — binding to a non-loopback host is an explicit operator decision made
through the application settings.
"""

from __future__ import annotations

import hmac

from .schemas import RemoteStatus


class RemoteAccess:
    """Configuration gate for optional remote access to the Nexus API."""

    def __init__(
        self,
        *,
        enabled: bool = False,
        host: str = "127.0.0.1",
        port: int = 0,
        token: str = "",
    ) -> None:
        self.enabled = enabled
        self.host = host
        self.port = port
        self._token = token

    def status(self) -> RemoteStatus:
        """Report the current remote-access configuration."""
        if not self.enabled:
            note = "Remote access is disabled."
        elif self.host in {"127.0.0.1", "localhost", "::1"}:
            note = "Enabled but bound to loopback; not reachable remotely."
        elif not self._token:
            note = "Enabled on a non-loopback host without a token — insecure; set a token."
        else:
            note = "Enabled with token authentication."
        return RemoteStatus(
            enabled=self.enabled,
            host=self.host,
            port=self.port,
            token_required=bool(self._token),
            note=note,
        )

    def verify_token(self, provided: str | None) -> bool:
        """Constant-time comparison of a supplied bearer token."""
        if not self.enabled:
            return True  # local mode: no token required
        if not self._token:
            return False  # misconfigured: never authenticate without a token
        if not provided:
            return False
        return hmac.compare_digest(self._token, provided)
