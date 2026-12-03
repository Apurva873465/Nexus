"""Tests for the tool abstraction, registry and built-in tools."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from core.permissions.base import PermissionLevel
from core.tools.base import Tool, ToolContext, ToolResult, ToolSpec, parse_arguments
from core.tools.builtin import (
    CalculatorTool,
    CurrentTimeTool,
    ListFilesTool,
    ReadFileTool,
    default_registry,
)
from core.tools.errors import (
    ToolExecutionError,
    ToolNotFoundError,
    ToolValidationError,
)
from core.tools.registry import ToolRegistry


def run(coro):
    return asyncio.run(coro)


class EchoTool(Tool):
    name = "echo"
    description = "Echo the given text."
    parameters = {
        "type": "object",
        "properties": {"text": {"type": "string"}},
        "required": ["text"],
    }
    permission_level = PermissionLevel.LOW
    category = "test"

    async def run(self, arguments, context):
        return ToolResult.success(str(arguments.get("text", "")))


@pytest.fixture
def context(tmp_path: Path) -> ToolContext:
    return ToolContext(workspace_root=tmp_path, run_id="run-1")


# --------------------------------------------------------------------------
# ToolResult / parse_arguments
# --------------------------------------------------------------------------
def test_tool_result_success_and_failure():
    ok = ToolResult.success("done", data={"x": 1})
    assert ok.ok is True
    assert ok.as_observation() == "done"
    bad = ToolResult.failure("boom")
    assert bad.ok is False
    assert bad.as_observation() == "ERROR: boom"


def test_parse_arguments_variants():
    assert parse_arguments(None) == {}
    assert parse_arguments("") == {}
    assert parse_arguments({"a": 1}) == {"a": 1}
    assert parse_arguments('{"a": 1}') == {"a": 1}
    assert parse_arguments("not json") == {"_raw": "not json"}
    assert parse_arguments("[1, 2]") == {"_value": [1, 2]}


def test_tool_spec_openai_schema():
    spec = ToolSpec(name="t", description="d", parameters={"type": "object"})
    schema = spec.openai_schema()
    assert schema["type"] == "function"
    assert schema["function"]["name"] == "t"
    assert schema["function"]["parameters"] == {"type": "object"}
    assert spec.permission_level is PermissionLevel.SAFE


def test_timed_run_sets_latency():
    result = run(EchoTool().timed_run({"text": "hi"}, ToolContext(workspace_root=Path("."))))
    assert result.ok and result.output == "hi"
    assert result.latency_ms is not None


# --------------------------------------------------------------------------
# registry
# --------------------------------------------------------------------------
def test_registry_register_lookup_and_names():
    registry = ToolRegistry()
    registry.register(EchoTool())
    assert registry.has("echo")
    assert registry.names() == ["echo"]
    assert registry.get("echo").name == "echo"
    assert registry.describe() == "- echo: Echo the given text."


def test_registry_rejects_unnamed_tool():
    registry = ToolRegistry()
    with pytest.raises(ValueError):
        registry.register(_AnonymousTool())


def test_registry_unknown_tool_raises():
    registry = ToolRegistry()
    with pytest.raises(ToolNotFoundError):
        registry.get("nope")


def test_registry_unregister():
    registry = ToolRegistry()
    registry.register(EchoTool())
    registry.unregister("echo")
    assert not registry.has("echo")
    registry.unregister("echo")  # idempotent


def test_registry_openai_schemas_and_subset():
    registry = ToolRegistry()
    registry.register(EchoTool())
    registry.register(CalculatorTool())
    schemas = registry.openai_schemas(["echo"])
    assert len(schemas) == 1
    assert schemas[0]["function"]["name"] == "echo"

    subset = registry.subset(["echo", "missing"])
    assert subset.names() == ["echo"]


def test_registry_specs_selection():
    registry = default_registry()
    specs = registry.specs(["calculate"])
    assert [s.name for s in specs] == ["calculate"]
    assert len(registry.specs()) == 4


class _AnonymousTool(Tool):
    name = ""

    async def run(self, arguments, context):  # pragma: no cover - never called
        return ToolResult.success("")


# --------------------------------------------------------------------------
# CalculatorTool
# --------------------------------------------------------------------------
def test_calculator_basic_arithmetic(context):
    result = run(CalculatorTool().run({"expression": "2 + 3 * 4"}, context))
    assert result.ok
    assert result.data["result"] == 14


def test_calculator_functions_and_constants(context):
    result = run(CalculatorTool().run({"expression": "sqrt(16) + min(2, 3)"}, context))
    assert result.ok
    assert result.data["result"] == 6


def test_calculator_rejects_huge_power(context):
    with pytest.raises(ToolValidationError):
        run(CalculatorTool().run({"expression": "2 ** 5000"}, context))


def test_calculator_division_by_zero(context):
    with pytest.raises(ToolExecutionError):
        run(CalculatorTool().run({"expression": "1 / 0"}, context))


def test_calculator_invalid_syntax(context):
    with pytest.raises(ToolValidationError):
        run(CalculatorTool().run({"expression": "2 +"}, context))


def test_calculator_rejects_non_expression(context):
    with pytest.raises(ToolValidationError):
        run(CalculatorTool().run({}, context))
    with pytest.raises(ToolValidationError):
        run(CalculatorTool().run({"expression": "__import__('os')"}, context))


# --------------------------------------------------------------------------
# CurrentTimeTool
# --------------------------------------------------------------------------
def test_current_time_local(context):
    result = run(CurrentTimeTool().run({}, context))
    assert result.ok
    assert "iso" in result.data


def test_current_time_named_timezone(context):
    result = run(CurrentTimeTool().run({"timezone": "Asia/Calcutta"}, context))
    assert result.ok
    assert result.data["timezone"] == "Asia/Calcutta"


def test_current_time_bad_timezone(context):
    with pytest.raises(ToolValidationError):
        run(CurrentTimeTool().run({"timezone": "Mars/Olympus"}, context))


# --------------------------------------------------------------------------
# filesystem tools
# --------------------------------------------------------------------------
def test_list_files_lists_entries(context, tmp_path: Path):
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    (tmp_path / "sub").mkdir()
    result = run(ListFilesTool().run({}, context))
    assert result.ok
    assert any(entry.startswith("a.txt") for entry in result.data["entries"])
    assert "sub/" in result.data["entries"]


def test_list_files_missing_dir(context):
    with pytest.raises(ToolExecutionError):
        run(ListFilesTool().run({"path": "nope"}, context))


def test_list_files_blocks_escape(context):
    with pytest.raises(ToolExecutionError):
        run(ListFilesTool().run({"path": ".."}, context))


def test_read_file_reads_content(context, tmp_path: Path):
    (tmp_path / "note.txt").write_text("line one\nline two", encoding="utf-8")
    result = run(ReadFileTool().run({"path": "note.txt"}, context))
    assert result.ok
    assert "line one" in result.output
    assert result.data["bytes"] >= 1


def test_read_file_truncates(context, tmp_path: Path):
    (tmp_path / "big.txt").write_text("x" * 50, encoding="utf-8")
    result = run(ReadFileTool().run({"path": "big.txt", "max_bytes": 10}, context))
    assert result.data["truncated"] is True
    assert "[truncated]" in result.output


def test_read_file_missing(context):
    with pytest.raises(ToolExecutionError):
        run(ReadFileTool().run({"path": "ghost.txt"}, context))


def test_read_file_requires_path(context):
    with pytest.raises(ToolValidationError):
        run(ReadFileTool().run({}, context))


def test_read_file_blocks_escape(context):
    with pytest.raises(ToolExecutionError):
        run(ReadFileTool().run({"path": "../../secret"}, context))


# --------------------------------------------------------------------------
# default registry
# --------------------------------------------------------------------------
def test_default_registry_contents():
    registry = default_registry()
    assert registry.names() == ["calculate", "current_time", "list_files", "read_file"]
    assert registry.get("read_file").permission_level is PermissionLevel.LOW
