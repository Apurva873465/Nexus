"""Built-in, safe tools available from Phase 3.

These are intentionally read-only / side-effect-free so the agent can run
autonomously without approval. Write / shell / network tools arrive with the
full permission system in Phase 5.
"""

from __future__ import annotations

import ast
import math
import operator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..permissions.base import PermissionLevel
from .base import Tool, ToolContext, ToolResult
from .errors import ToolExecutionError, ToolValidationError
from .registry import ToolRegistry

# --------------------------------------------------------------------------
# calculator
# --------------------------------------------------------------------------
_BIN_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCTIONS: dict[str, Any] = {
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
    "log2": math.log2,
    "exp": math.exp,
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "pow": pow,
    "floor": math.floor,
    "ceil": math.ceil,
}
_CONSTANTS = {"pi": math.pi, "e": math.e, "tau": math.tau}
_MAX_POWER = 1000


def _eval_node(node: ast.AST) -> float:
    if isinstance(node, ast.Expression):
        return _eval_node(node.body)
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ToolValidationError("Only numeric constants are allowed.")
        return float(node.value)
    if isinstance(node, ast.BinOp):
        op = _BIN_OPS.get(type(node.op))
        if op is None:
            raise ToolValidationError("Unsupported operator.")
        left, right = _eval_node(node.left), _eval_node(node.right)
        if op is operator.pow and abs(right) > _MAX_POWER:
            raise ToolValidationError("Exponent too large.")
        return op(left, right)
    if isinstance(node, ast.UnaryOp):
        op = _UNARY_OPS.get(type(node.op))
        if op is None:
            raise ToolValidationError("Unsupported unary operator.")
        return op(_eval_node(node.operand))
    if isinstance(node, ast.Name):
        if node.id in _CONSTANTS:
            return _CONSTANTS[node.id]
        raise ToolValidationError(f"Unknown name '{node.id}'.")
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name) or node.func.id not in _FUNCTIONS:
            raise ToolValidationError("Unsupported function.")
        args = [_eval_node(a) for a in node.args]
        return _FUNCTIONS[node.func.id](*args)
    raise ToolValidationError(f"Unsupported expression element: {type(node).__name__}.")


class CalculatorTool(Tool):
    name = "calculate"
    description = "Evaluate a mathematical expression (numbers, + - * / % ** and math functions)."
    parameters = {
        "type": "object",
        "properties": {
            "expression": {
                "type": "string",
                "description": "The arithmetic expression, e.g. 'sqrt(16) + 2 * pi'.",
            }
        },
        "required": ["expression"],
    }
    permission_level = PermissionLevel.SAFE
    category = "compute"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        expression = arguments.get("expression")
        if not isinstance(expression, str) or not expression.strip():
            raise ToolValidationError("'expression' must be a non-empty string.")
        try:
            tree = ast.parse(expression, mode="eval")
        except SyntaxError as exc:
            raise ToolValidationError(f"Invalid expression syntax: {exc.msg}.") from exc
        try:
            value = _eval_node(tree)
        except ToolValidationError:
            raise
        except ZeroDivisionError as exc:
            raise ToolExecutionError("Division by zero.") from exc
        if value == int(value):
            value = int(value)
        return ToolResult.success(f"{expression} = {value}", data={"result": value})


# --------------------------------------------------------------------------
# current time
# --------------------------------------------------------------------------
class CurrentTimeTool(Tool):
    name = "current_time"
    description = "Return the current date and time, optionally in a named timezone."
    parameters = {
        "type": "object",
        "properties": {
            "timezone": {
                "type": "string",
                "description": "IANA timezone name, e.g. 'Asia/Calcutta'. Defaults to local time.",
            }
        },
    }
    permission_level = PermissionLevel.SAFE
    category = "compute"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        tz_name = arguments.get("timezone")
        tz = None
        if tz_name:
            try:
                from zoneinfo import ZoneInfo

                tz = ZoneInfo(str(tz_name))
            except Exception as exc:  # noqa: BLE001 - invalid tz name
                raise ToolValidationError(f"Unknown timezone '{tz_name}'.") from exc
        now = datetime.now(tz) if tz else datetime.now().astimezone()
        return ToolResult.success(
            now.isoformat(timespec="seconds"),
            data={"iso": now.isoformat(timespec="seconds"), "timezone": str(tz or now.tzinfo)},
        )


# --------------------------------------------------------------------------
# filesystem (read-only, workspace-contained)
# --------------------------------------------------------------------------
def _resolve_within(root: Path, relative: str) -> Path:
    """Resolve *relative* against *root*, refusing anything outside the root."""
    from .paths import resolve_within

    return resolve_within(root, relative)


class ListFilesTool(Tool):
    name = "list_files"
    description = "List files and folders inside the Nexus workspace directory."
    parameters = {
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "Workspace-relative directory. Defaults to the workspace root.",
            },
            "max_entries": {"type": "integer", "description": "Max entries to return (default 100)."},
        },
    }
    permission_level = PermissionLevel.SAFE
    category = "filesystem"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        relative = str(arguments.get("path") or ".")
        max_entries = int(arguments.get("max_entries") or 100)
        target = _resolve_within(context.workspace_root, relative)
        if not target.exists():
            raise ToolExecutionError(f"Path not found: {relative}")
        if not target.is_dir():
            raise ToolExecutionError(f"Not a directory: {relative}")

        entries = sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name.lower()))
        rendered: list[str] = []
        for entry in entries[:max_entries]:
            if entry.is_dir():
                rendered.append(f"{entry.name}/")
            else:
                try:
                    size = entry.stat().st_size
                except OSError:
                    size = 0
                rendered.append(f"{entry.name} ({size} bytes)")
        suffix = "" if len(entries) <= max_entries else f"\n...and {len(entries) - max_entries} more"
        listing = "\n".join(rendered) or "(empty)"
        return ToolResult.success(
            f"Contents of {relative}:\n{listing}{suffix}",
            data={"path": relative, "count": len(entries), "entries": rendered},
        )


class ReadFileTool(Tool):
    name = "read_file"
    description = "Read the text contents of a file inside the Nexus workspace."
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Workspace-relative file path."},
            "max_bytes": {
                "type": "integer",
                "description": "Maximum bytes to read (default 20000).",
            },
        },
        "required": ["path"],
    }
    permission_level = PermissionLevel.LOW
    category = "filesystem"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        relative = arguments.get("path")
        if not isinstance(relative, str) or not relative.strip():
            raise ToolValidationError("'path' must be a non-empty string.")
        max_bytes = int(arguments.get("max_bytes") or 20000)
        target = _resolve_within(context.workspace_root, relative)
        if not target.exists() or not target.is_file():
            raise ToolExecutionError(f"File not found: {relative}")
        try:
            raw = target.read_bytes()[: max_bytes + 1]
        except OSError as exc:
            raise ToolExecutionError(f"Could not read file: {exc}") from exc
        truncated = len(raw) > max_bytes
        text = raw[:max_bytes].decode("utf-8", errors="replace")
        note = "\n...[truncated]" if truncated else ""
        return ToolResult.success(
            f"Contents of {relative}:\n{text}{note}",
            data={"path": relative, "truncated": truncated, "bytes": len(raw)},
        )


def default_registry() -> ToolRegistry:
    """Build a registry with the Phase 3 built-in tools."""
    registry = ToolRegistry()
    for tool in (CalculatorTool(), CurrentTimeTool(), ListFilesTool(), ReadFileTool()):
        registry.register(tool)
    return registry
