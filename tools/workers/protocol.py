"""Shared JSON-line protocol for automation workers (Phase 5).

A worker reads one JSON request per line from stdin::

    {"id": 1, "action": "navigate", "params": {"url": "https://example.com"}}

and writes exactly one JSON response per line to stdout::

    {"id": 1, "ok": true, "result": {"summary": "Navigated to ..."}}
    {"id": 1, "ok": false, "error": "RuntimeError: ..."}

Only the protocol may be written to stdout; workers log diagnostics to stderr.
"""

from __future__ import annotations

import json
import sys
from typing import Any, Callable

Handler = Callable[[str, dict], "dict | None"]


def serve(handler: Handler) -> None:
    """Serve requests until stdin closes."""
    stdin = sys.stdin
    stdout = sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError as exc:  # pragma: no cover - malformed input
            print(f"[worker] ignoring malformed request: {exc}", file=sys.stderr, flush=True)
            continue

        request_id = message.get("id")
        action = message.get("action") or ""
        params = message.get("params") or {}
        if not isinstance(params, dict):
            params = {"value": params}
        try:
            result = handler(action, params)
            response: dict[str, Any] = {"id": request_id, "ok": True, "result": result or {}}
        except Exception as exc:  # noqa: BLE001 - every failure is reported to the caller
            print(f"[worker] action '{action}' failed: {exc}", file=sys.stderr, flush=True)
            response = {
                "id": request_id,
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
            }
        stdout.write(json.dumps(response) + "\n")
        stdout.flush()
