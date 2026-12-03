"""Workspace path containment helpers (shared by filesystem tools)."""

from __future__ import annotations

from pathlib import Path

from .errors import ToolExecutionError


def resolve_within(root: Path | str, relative: str | Path) -> Path:
    """Resolve *relative* against *root*, refusing absolute paths and escapes.

    Every filesystem tool routes its target through here so that no tool can
    read, write or delete anything outside the approved workspace directory.
    """
    root = Path(root).resolve()
    candidate = Path(relative)
    if candidate.is_absolute():
        raise ToolExecutionError(
            f"Absolute path '{candidate}' is not allowed; use a workspace-relative path."
        )
    target = (root / candidate).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ToolExecutionError(
            f"Path '{relative}' escapes the workspace and is not allowed."
        ) from exc
    return target
