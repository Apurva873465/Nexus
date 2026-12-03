"""Phase 5 tests: workspace path containment and the filesystem write tools."""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from core.tools.base import ToolContext
from core.tools.errors import ToolExecutionError, ToolValidationError
from core.tools.files import (
    FILESYSTEM_TOOLS,
    DeleteDirTool,
    DeleteFileTool,
    EditFileTool,
    MakeDirTool,
    MovePathTool,
    WriteFileTool,
)
from core.tools.paths import resolve_within
from core.tools.validation import validate_arguments


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def context(tmp_path: Path) -> ToolContext:
    return ToolContext(workspace_root=tmp_path, run_id="run-fs")


# --------------------------------------------------------------------------
# resolve_within
# --------------------------------------------------------------------------
def test_resolve_within_allows_relative(tmp_path: Path):
    assert resolve_within(tmp_path, "a/b.txt") == (tmp_path / "a" / "b.txt").resolve()


def test_resolve_within_rejects_absolute(tmp_path: Path):
    with pytest.raises(ToolExecutionError):
        resolve_within(tmp_path, "C:/Windows/System32")


def test_resolve_within_rejects_escape(tmp_path: Path):
    with pytest.raises(ToolExecutionError):
        resolve_within(tmp_path, "../outside.txt")


# --------------------------------------------------------------------------
# WriteFileTool
# --------------------------------------------------------------------------
def test_write_file_creates_content(context, tmp_path: Path):
    result = run(WriteFileTool().run({"path": "notes/a.txt", "content": "hello"}, context))
    assert result.ok
    assert (tmp_path / "notes" / "a.txt").read_text(encoding="utf-8") == "hello"
    assert result.data["bytes"] == 5


def test_write_file_append(context, tmp_path: Path):
    run(WriteFileTool().run({"path": "a.txt", "content": "one"}, context))
    run(WriteFileTool().run({"path": "a.txt", "content": "two", "append": True}, context))
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "onetwo"


def test_write_file_requires_arguments(context):
    with pytest.raises(ToolValidationError):
        validate_arguments(WriteFileTool().parameters, {"path": "a.txt"}, tool="write_file")


def test_write_file_rejects_directory(context, tmp_path: Path):
    (tmp_path / "adir").mkdir()
    with pytest.raises(ToolExecutionError):
        run(WriteFileTool().run({"path": "adir", "content": "x"}, context))


# --------------------------------------------------------------------------
# EditFileTool
# --------------------------------------------------------------------------
def test_edit_file_replaces_single(context, tmp_path: Path):
    (tmp_path / "a.txt").write_text("foo bar baz", encoding="utf-8")
    result = run(
        EditFileTool().run({"path": "a.txt", "old_string": "foo", "new_string": "qux"}, context)
    )
    assert result.ok
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "qux bar baz"


def test_edit_file_replace_all(context, tmp_path: Path):
    (tmp_path / "a.txt").write_text("foo bar foo", encoding="utf-8")
    run(
        EditFileTool().run(
            {"path": "a.txt", "old_string": "foo", "new_string": "baz", "replace_all": True},
            context,
        )
    )
    assert (tmp_path / "a.txt").read_text(encoding="utf-8") == "baz bar baz"


def test_edit_file_ambiguous_without_replace_all(context, tmp_path: Path):
    (tmp_path / "a.txt").write_text("foo foo", encoding="utf-8")
    with pytest.raises(ToolExecutionError):
        run(EditFileTool().run({"path": "a.txt", "old_string": "foo", "new_string": "x"}, context))


def test_edit_file_missing_old_string(context, tmp_path: Path):
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    with pytest.raises(ToolExecutionError):
        run(EditFileTool().run({"path": "a.txt", "old_string": "zzz", "new_string": "x"}, context))


def test_edit_file_empty_old_string(context, tmp_path: Path):
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    with pytest.raises(ToolValidationError):
        run(EditFileTool().run({"path": "a.txt", "old_string": "", "new_string": "x"}, context))


def test_edit_file_missing_file(context):
    with pytest.raises(ToolExecutionError):
        run(EditFileTool().run({"path": "ghost.txt", "old_string": "a", "new_string": "b"}, context))


# --------------------------------------------------------------------------
# MakeDirTool
# --------------------------------------------------------------------------
def test_make_dir_creates_nested(context, tmp_path: Path):
    result = run(MakeDirTool().run({"path": "a/b/c"}, context))
    assert result.ok and (tmp_path / "a" / "b" / "c").is_dir()


def test_make_dir_existing_is_ok(context, tmp_path: Path):
    (tmp_path / "a").mkdir()
    result = run(MakeDirTool().run({"path": "a"}, context))
    assert result.ok and "already exists" in result.output


def test_make_dir_conflicting_file(context, tmp_path: Path):
    (tmp_path / "a").write_text("x", encoding="utf-8")
    with pytest.raises(ToolExecutionError):
        run(MakeDirTool().run({"path": "a"}, context))


# --------------------------------------------------------------------------
# MovePathTool
# --------------------------------------------------------------------------
def test_move_path_renames(context, tmp_path: Path):
    (tmp_path / "a.txt").write_text("data", encoding="utf-8")
    result = run(MovePathTool().run({"source": "a.txt", "destination": "b.txt"}, context))
    assert result.ok
    assert not (tmp_path / "a.txt").exists()
    assert (tmp_path / "b.txt").read_text(encoding="utf-8") == "data"


def test_move_path_refuses_existing_destination(context, tmp_path: Path):
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    (tmp_path / "b.txt").write_text("b", encoding="utf-8")
    with pytest.raises(ToolExecutionError):
        run(MovePathTool().run({"source": "a.txt", "destination": "b.txt"}, context))


def test_move_path_overwrite(context, tmp_path: Path):
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    (tmp_path / "b.txt").write_text("b", encoding="utf-8")
    result = run(
        MovePathTool().run(
            {"source": "a.txt", "destination": "b.txt", "overwrite": True}, context
        )
    )
    assert result.ok and (tmp_path / "b.txt").read_text(encoding="utf-8") == "a"


def test_move_path_risk_only_marks_overwrite(context):
    tool = MovePathTool()
    assert not tool.assess_risk({"overwrite": False}, context).risky
    assert tool.assess_risk({"overwrite": True}, context).risky


# --------------------------------------------------------------------------
# DeleteFileTool / DeleteDirTool
# --------------------------------------------------------------------------
def test_delete_file(context, tmp_path: Path):
    (tmp_path / "a.txt").write_text("x", encoding="utf-8")
    result = run(DeleteFileTool().run({"path": "a.txt"}, context))
    assert result.ok and not (tmp_path / "a.txt").exists()


def test_delete_file_missing(context):
    with pytest.raises(ToolExecutionError):
        run(DeleteFileTool().run({"path": "ghost.txt"}, context))


def test_delete_file_rejects_directory(context, tmp_path: Path):
    (tmp_path / "adir").mkdir()
    with pytest.raises(ToolExecutionError):
        run(DeleteFileTool().run({"path": "adir"}, context))


def test_delete_dir_empty(context, tmp_path: Path):
    (tmp_path / "adir").mkdir()
    result = run(DeleteDirTool().run({"path": "adir"}, context))
    assert result.ok and not (tmp_path / "adir").exists()


def test_delete_dir_recursive(context, tmp_path: Path):
    nested = tmp_path / "adir" / "inner"
    nested.mkdir(parents=True)
    (nested / "f.txt").write_text("x", encoding="utf-8")
    result = run(DeleteDirTool().run({"path": "adir", "recursive": True}, context))
    assert result.ok and not (tmp_path / "adir").exists()


def test_delete_dir_non_empty_without_recursive(context, tmp_path: Path):
    (tmp_path / "adir").mkdir()
    (tmp_path / "adir" / "f.txt").write_text("x", encoding="utf-8")
    with pytest.raises(ToolExecutionError):
        run(DeleteDirTool().run({"path": "adir"}, context))


def test_delete_dir_refuses_workspace_root(context):
    with pytest.raises(ToolExecutionError):
        run(DeleteDirTool().run({"path": ".", "recursive": True}, context))


def test_destructive_tools_flagged_risky(context):
    assert DeleteFileTool().assess_risk({"path": "a.txt"}, context).risky
    assert DeleteDirTool().assess_risk({"path": "a"}, context).risky


def test_filesystem_tools_tuple():
    assert len(FILESYSTEM_TOOLS) == 6
