"""Robust JSON extraction from LLM text output.

Models frequently wrap JSON in prose or ```json fenced blocks. This helper
recovers the first well-formed JSON value so planning/verification prompts can
be parsed without brittle string handling.
"""

from __future__ import annotations

import json
from typing import Any


def _balanced_slice(text: str, start: int) -> str | None:
    """Return the substring starting at *start* up to its matching bracket."""
    opening = text[start]
    closing = {"{": "}", "[": "]"}[opening]
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == opening:
            depth += 1
        elif char == closing:
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return None


def extract_json(text: str) -> Any | None:
    """Parse the first JSON object/array found in *text*, or ``None``."""
    if not text:
        return None

    stripped = text.strip()
    # Direct parse (covers clean JSON and ```json ... ``` trimmed by callers).
    try:
        return json.loads(stripped)
    except ValueError:
        pass

    # Strip a leading/trailing markdown fence if present.
    if stripped.startswith("```"):
        inner = stripped.split("```")
        # inner[1] is the fenced body (possibly prefixed with a language tag).
        if len(inner) >= 2:
            body = inner[1]
            newline = body.find("\n")
            if newline != -1:
                body = body[newline + 1 :]
            try:
                return json.loads(body.strip())
            except ValueError:
                pass

    for start, char in enumerate(text):
        if char in "{[":
            candidate = _balanced_slice(text, start)
            if not candidate:
                continue
            try:
                return json.loads(candidate)
            except ValueError:
                continue
    return None
