"""Execution limits for the tool runtime (Phase 5)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class RunnerLimits:
    """Bounds applied to every tool execution.

    ``*_timeout`` seconds cap a single tool invocation; ``max_output_bytes``
    caps captured stdout/stderr; ``max_processes`` caps concurrently tracked
    worker processes.
    """

    tool_timeout: float = 60.0
    command_timeout: float = 60.0
    python_timeout: float = 60.0
    browser_timeout: float = 30.0
    desktop_timeout: float = 30.0
    max_output_bytes: int = 200_000
    max_processes: int = 16
    tool_retries: int = 1
    approval_timeout: float = 120.0
