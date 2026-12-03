"""Execution and process-management tools (Phase 5).

These are the tools that actually touch the machine: running shell commands,
running Python snippets, and inspecting/killing the worker processes Nexus has
spawned. They *never* run anything themselves - they delegate to the
:class:`~core.execution.engine.ExecutionEngine` and
:class:`~core.execution.processes.ProcessRegistry` handed to a run through
``context.metadata['runtime']``.

Every command/Python tool is HIGH risk, so the guard policy holds it for
explicit approval before it runs.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..permissions.base import PermissionLevel
from ..permissions.risk import RiskAssessment
from .base import Tool, ToolContext, ToolResult
from .errors import ToolExecutionError, ToolValidationError
from .paths import resolve_within

if TYPE_CHECKING:  # pragma: no cover - typing only, avoids an import cycle
    from ..execution.runtime import ToolRuntime


def _runtime(context: ToolContext) -> "ToolRuntime":
    """Fetch the execution runtime for this run or fail loudly."""
    runtime = context.metadata.get("runtime")
    if runtime is None or getattr(runtime, "engine", None) is None:
        raise ToolExecutionError("The execution runtime is not available for this run.")
    return runtime


def _clamp_timeout(requested: Any, ceiling: float) -> float | None:
    """Clamp an optional model-supplied timeout into ``(0, ceiling]``."""
    if requested is None:
        return None
    try:
        value = float(requested)
    except (TypeError, ValueError) as exc:
        raise ToolValidationError("'timeout' must be a number of seconds.") from exc
    if value <= 0:
        raise ToolValidationError("'timeout' must be greater than zero.")
    return min(value, ceiling)


class RunCommandTool(Tool):
    name = "run_command"
    description = (
        "Run a shell command on the user's machine and capture its output. "
        "Requires explicit approval."
    )
    parameters = {
        "type": "object",
        "properties": {
            "command": {"type": "string", "description": "The shell command to run."},
            "cwd": {
                "type": "string",
                "description": "Workspace-relative working directory (default: workspace root).",
            },
            "timeout": {"type": "number", "description": "Seconds before the command is killed."},
        },
        "required": ["command"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.HIGH
    category = "execution"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        runtime = _runtime(context)
        engine = runtime.engine
        cwd = None
        if arguments.get("cwd"):
            cwd = resolve_within(context.workspace_root, arguments["cwd"])
        timeout = _clamp_timeout(arguments.get("timeout"), engine.limits.command_timeout)
        result = await engine.run_command(
            arguments["command"], cwd=cwd, run_id=context.run_id, timeout=timeout
        )
        if result.ok:
            return ToolResult.success(
                result.as_text(),
                data={
                    "exit_code": result.exit_code,
                    "duration_ms": result.duration_ms,
                    "truncated": result.truncated,
                },
            )
        return ToolResult.failure(
            result.error or "Command failed.",
            latency_ms=result.duration_ms,
        )

    def assess_risk(self, arguments: dict[str, Any], context: ToolContext) -> RiskAssessment:
        return RiskAssessment.at_risk(
            f"Running the shell command {arguments.get('command')!r} can change or harm your system."
        )


class RunPythonTool(Tool):
    name = "run_python"
    description = (
        "Run a Python snippet with the project interpreter and capture its output. "
        "Requires explicit approval."
    )
    parameters = {
        "type": "object",
        "properties": {
            "code": {"type": "string", "description": "The Python code to execute."},
            "argv": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Optional command-line arguments exposed via sys.argv.",
            },
            "cwd": {
                "type": "string",
                "description": "Workspace-relative working directory (default: workspace root).",
            },
            "timeout": {"type": "number", "description": "Seconds before the snippet is killed."},
        },
        "required": ["code"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.HIGH
    category = "execution"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        runtime = _runtime(context)
        engine = runtime.engine
        cwd = None
        if arguments.get("cwd"):
            cwd = resolve_within(context.workspace_root, arguments["cwd"])
        timeout = _clamp_timeout(arguments.get("timeout"), engine.limits.python_timeout)
        result = await engine.run_python(
            arguments["code"],
            argv=list(arguments.get("argv") or []),
            cwd=cwd,
            run_id=context.run_id,
            timeout=timeout,
        )
        if result.ok:
            return ToolResult.success(
                result.as_text(),
                data={"exit_code": result.exit_code, "duration_ms": result.duration_ms},
            )
        return ToolResult.failure(
            result.error or "Python execution failed.", latency_ms=result.duration_ms
        )

    def assess_risk(self, arguments: dict[str, Any], context: ToolContext) -> RiskAssessment:
        return RiskAssessment.at_risk(
            "Running arbitrary Python code can change files, install packages or harm your system."
        )


class ListProcessesTool(Tool):
    name = "list_processes"
    description = "List the worker processes Nexus is running or recently finished."
    parameters = {
        "type": "object",
        "properties": {
            "active_only": {
                "type": "boolean",
                "description": "Only show processes that are still running (default true).",
            }
        },
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.LOW
    category = "execution"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        runtime = _runtime(context)
        if runtime.processes is None:
            raise ToolExecutionError("The process registry is not available for this run.")
        active_only = bool(arguments.get("active_only", True))
        records = runtime.processes.list(active_only=active_only)
        if not records:
            return ToolResult.success("No processes.", data={"processes": []})
        lines = []
        for record in records:
            info = record.summary()
            line = (
                f"{info['id']} [{info['kind']}] pid={info['pid']} "
                f"status={info['status']} {info['duration_ms']}ms - {info['command']}"
            )
            lines.append(line)
        return ToolResult.success(
            "Processes:\n" + "\n".join(lines),
            data={"processes": [r.summary() for r in records]},
        )


class KillProcessTool(Tool):
    name = "kill_process"
    description = "Terminate a worker process Nexus started (by its process id). Requires approval."
    parameters = {
        "type": "object",
        "properties": {
            "process_id": {"type": "string", "description": "The tracked process id."},
        },
        "required": ["process_id"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.HIGH
    category = "execution"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        runtime = _runtime(context)
        if runtime.processes is None:
            raise ToolExecutionError("The process registry is not available for this run.")
        process_id = arguments["process_id"]
        record = runtime.processes.get(process_id)
        if record is None:
            raise ToolExecutionError(f"No tracked process with id '{process_id}'.")
        killed = await runtime.processes.terminate(process_id)
        if not killed:
            return ToolResult.failure(
                f"Process '{process_id}' is not running (status: {record.status.value})."
            )
        return ToolResult.success(
            f"Terminated process {process_id}.", data={"process_id": process_id}
        )

    def assess_risk(self, arguments: dict[str, Any], context: ToolContext) -> RiskAssessment:
        return RiskAssessment.at_risk(
            f"Killing process '{arguments.get('process_id')}' can interrupt work in progress."
        )


EXEC_TOOLS = (
    RunCommandTool,
    RunPythonTool,
    ListProcessesTool,
    KillProcessTool,
)
