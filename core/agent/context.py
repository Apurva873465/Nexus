"""Conversation context management.

Holds the running message history for a conversation and produces the message
list sent to the model, trimming older turns so the prompt stays within a
character budget on memory-constrained machines.
"""

from __future__ import annotations

from ..llm.schemas import ChatMessage


class ConversationContext:
    """A bounded, ordered conversation history."""

    def __init__(
        self,
        system_prompt: str,
        *,
        history: list[ChatMessage] | None = None,
        max_chars: int = 24000,
    ) -> None:
        self.system_prompt = system_prompt
        self.max_chars = max_chars
        self._history: list[ChatMessage] = list(history or [])

    # -- mutation ---------------------------------------------------------
    def add(self, message: ChatMessage) -> None:
        self._history.append(message)

    def add_user(self, content: str) -> None:
        self.add(ChatMessage(role="user", content=content))

    def add_assistant(self, content: str) -> None:
        self.add(ChatMessage(role="assistant", content=content))

    # -- access -----------------------------------------------------------
    @property
    def history(self) -> list[ChatMessage]:
        return list(self._history)

    def messages(self, *, user_message: str | None = None) -> list[ChatMessage]:
        """System prompt + trimmed history + optional new user message."""
        history = list(self._history)
        if user_message is not None:
            history.append(ChatMessage(role="user", content=user_message))
        return [ChatMessage(role="system", content=self.system_prompt), *self._trim(history)]

    # -- internals --------------------------------------------------------
    def _trim(self, messages: list[ChatMessage]) -> list[ChatMessage]:
        """Keep the most recent messages within the character budget."""
        budget = self.max_chars
        kept: list[ChatMessage] = []
        for message in reversed(messages):
            size = len(message.content or "")
            if kept and budget - size < 0:
                break
            budget -= size
            kept.append(message)
        kept.reverse()
        return kept
