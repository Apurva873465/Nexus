"""Tool subsystem: abstraction, registry, built-in and Phase 5-10 tools.

``default_registry()`` returns the small, safe Phase 3 set (used by tests and
as a minimal baseline). ``build_registry()`` returns the full set — filesystem
writes, shell/Python execution, process management, browser/desktop automation,
the Phase 6 media studio, the Phase 7 image studio, the Phase 9 document
studio and the Phase 10 memory studio — which the agent uses by default.
"""

from __future__ import annotations

from .automation import (
    AUTOMATION_TOOLS,
    AutomationStatusTool,
    BrowserCaptureTool,
    BrowserInteractTool,
    BrowserNavigateTool,
    BrowserReadTool,
    BrowserSessionTool,
    DesktopControlTool,
    DesktopScreenTool,
)
from .base import Tool, ToolContext, ToolResult, ToolSpec, parse_arguments
from .builtin import (
    CalculatorTool,
    CurrentTimeTool,
    ListFilesTool,
    ReadFileTool,
    default_registry,
)
from .errors import (
    ToolError,
    ToolExecutionError,
    ToolNotFoundError,
    ToolPermissionError,
    ToolValidationError,
)
from .documents import DOCUMENT_TOOLS
from .exec import EXEC_TOOLS, KillProcessTool, ListProcessesTool, RunCommandTool, RunPythonTool
from .files import (
    FILESYSTEM_TOOLS,
    DeleteDirTool,
    DeleteFileTool,
    EditFileTool,
    MakeDirTool,
    MovePathTool,
    WriteFileTool,
)
from .images import IMAGE_TOOLS
from .media import MEDIA_TOOLS
from .memory import MEMORY_TOOLS
from .autonomy import AUTONOMY_TOOLS
from .registry import ToolRegistry

__all__ = [
    "Tool",
    "ToolContext",
    "ToolResult",
    "ToolSpec",
    "parse_arguments",
    "ToolRegistry",
    "ToolError",
    "ToolExecutionError",
    "ToolNotFoundError",
    "ToolPermissionError",
    "ToolValidationError",
    "CalculatorTool",
    "CurrentTimeTool",
    "ListFilesTool",
    "ReadFileTool",
    "default_registry",
    "build_registry",
    # filesystem (Phase 5)
    "WriteFileTool",
    "EditFileTool",
    "MakeDirTool",
    "MovePathTool",
    "DeleteFileTool",
    "DeleteDirTool",
    "FILESYSTEM_TOOLS",
    # execution (Phase 5)
    "RunCommandTool",
    "RunPythonTool",
    "ListProcessesTool",
    "KillProcessTool",
    "EXEC_TOOLS",
    # automation (Phase 8)
    "AutomationStatusTool",
    "BrowserSessionTool",
    "BrowserNavigateTool",
    "BrowserInteractTool",
    "BrowserReadTool",
    "BrowserCaptureTool",
    "DesktopControlTool",
    "DesktopScreenTool",
    "AUTOMATION_TOOLS",
    # media (Phase 6)
    "MEDIA_TOOLS",
    # images (Phase 7)
    "IMAGE_TOOLS",
    # documents (Phase 9)
    "DOCUMENT_TOOLS",
    # memory (Phase 10)
    "MEMORY_TOOLS",
    # autonomy (Phase 13)
    "AUTONOMY_TOOLS",
]


def build_registry() -> ToolRegistry:
    """Assemble the full Phase 5/6/7/8/9/10/13 tool set into a registry."""
    registry = default_registry()
    for tool_cls in (
        *FILESYSTEM_TOOLS,
        *EXEC_TOOLS,
        *AUTOMATION_TOOLS,
        *MEDIA_TOOLS,
        *IMAGE_TOOLS,
        *DOCUMENT_TOOLS,
        *MEMORY_TOOLS,
        *AUTONOMY_TOOLS,
    ):
        registry.register(tool_cls())
    return registry
