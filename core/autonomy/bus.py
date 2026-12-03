"""In-memory message bus for agent-to-agent communication (Phase 13).

Specialist agents publish their findings and artifacts on the bus so later
agents in a pipeline can build on earlier work. The bus keeps a bounded,
thread-safe history and exposes simple topic/sender filters.
"""

from __future__ import annotations

import threading

from .schemas import AgentMessage


class MessageBus:
    """A small, bounded pub/sub history shared by coordinating agents."""

    def __init__(self, *, history_limit: int = 500) -> None:
        self._history_limit = max(1, int(history_limit))
        self._messages: list[AgentMessage] = []
        self._lock = threading.Lock()

    def publish(
        self,
        sender: str,
        topic: str,
        content: str,
        data: dict | None = None,
    ) -> AgentMessage:
        """Append a message to the bus and return it."""
        message = AgentMessage(
            sender=sender, topic=topic, content=content, data=dict(data or {})
        )
        with self._lock:
            self._messages.append(message)
            if len(self._messages) > self._history_limit:
                del self._messages[: len(self._messages) - self._history_limit]
        return message

    def messages(
        self, *, topic: str | None = None, sender: str | None = None
    ) -> list[AgentMessage]:
        """Return matching messages, oldest first."""
        with self._lock:
            snapshot = list(self._messages)
        if topic is not None:
            snapshot = [m for m in snapshot if m.topic == topic]
        if sender is not None:
            snapshot = [m for m in snapshot if m.sender == sender]
        return snapshot

    def latest(self, topic: str) -> AgentMessage | None:
        """Return the most recent message on *topic*, or ``None``."""
        for message in reversed(self.messages(topic=topic)):
            return message
        return None

    def transcript(self, *, topic: str | None = None) -> str:
        """Render messages as a compact, chronological transcript."""
        lines = []
        for message in self.messages(topic=topic):
            detail = f" — {message.content}" if message.content else ""
            lines.append(f"[{message.sender}] ({message.topic}){detail}")
        return "\n".join(lines)

    def clear(self) -> None:
        with self._lock:
            self._messages.clear()

    def __len__(self) -> int:
        with self._lock:
            return len(self._messages)
