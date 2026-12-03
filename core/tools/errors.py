"""Tool-related errors.

Kept separate from the provider errors so the executor can distinguish "the
model failed" from "the tool failed" and recover appropriately.
"""

from __future__ import annotations


class ToolError(Exception):
    """Base class for all tool errors."""

    def __init__(
        self,
        message: str,
        *,
        tool: str | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.tool = tool
        self.retryable = retryable


class ToolNotFoundError(ToolError):
    """Raised when a requested tool is not registered."""


class ToolValidationError(ToolError):
    """Raised when tool arguments do not match the tool contract."""


class ToolExecutionError(ToolError):
    """Raised when a tool fails while running."""


class ToolPermissionError(ToolError):
    """Raised when a tool call is denied by the permission policy."""
