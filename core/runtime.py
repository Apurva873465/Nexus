"""Shared runtime primitives used by the agent and executor.

Kept dependency-free so both the planner/executor and the agent brain can import
it without creating import cycles.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field


class AgentCancelled(Exception):
    """Raised inside a run when cancellation has been requested."""


@dataclass
class CancellationToken:
    """A cooperative cancellation flag shared across a single agent run."""

    _event: asyncio.Event = field(default_factory=asyncio.Event)

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def cancel(self) -> None:
        self._event.set()

    def raise_if_cancelled(self) -> None:
        if self._event.is_set():
            raise AgentCancelled("Run cancelled by user.")
