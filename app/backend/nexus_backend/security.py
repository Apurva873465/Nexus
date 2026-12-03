"""HTTP security hardening for the Nexus backend (Phase 12).

Adds a small set of defensive response headers to every HTTP response. Nexus
is a local desktop application whose API serves JSON and file bytes (never its
own HTML documents), so the policy is deliberately strict:

- no MIME sniffing, no framing, no referrer leakage;
- a ``default-src 'none'`` content policy for the API's own responses;
- no access to geolocation, microphone, camera or USB.

The headers are attached with ``setdefault`` so a handler may override any of
them, and they only touch response headers, so they add no measurable overhead.
``Cross-Origin-Resource-Policy`` is intentionally omitted: in development the
web UI is served from ``localhost:1420`` while the API is on ``127.0.0.1:8765``
(and under Tauri from ``tauri.localhost``), so a restrictive CORP would block
the File Explorer / Output Gallery previews.
"""

from __future__ import annotations

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

# The API returns JSON or raw file bytes, never a browsable document of its own.
_API_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"

SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": _API_CSP,
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=(), usb=()",
    "X-Permitted-Cross-Domain-Policies": "none",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach the standard Nexus security headers to every response."""

    def __init__(self, app: ASGIApp, headers: dict[str, str] | None = None) -> None:
        super().__init__(app)
        self.headers: dict[str, str] = {**SECURITY_HEADERS, **(headers or {})}

    async def dispatch(self, request: Request, call_next) -> Response:  # noqa: ANN001
        response = await call_next(request)
        for key, value in self.headers.items():
            response.headers.setdefault(key, value)
        return response
