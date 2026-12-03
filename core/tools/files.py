"""Workspace filesystem tools (Phase 5).

Read/list live in :mod:`core.tools.builtin`; this module adds the writing,
editing and directory-management tools. Every path is resolved through
:func:`core.tools.paths.resolve_within`, so no operation can escape the
workspace. Destructive tools (delete) are HIGH and flagged as risky, so the
guard policy asks for approval.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

from ..permissions.base import PermissionLevel
from ..permissions.risk import RiskAssessment
from .base import Tool, ToolContext, ToolResult
from .errors import ToolExecutionError, ToolValidationError
from .paths import resolve_within


class WriteFileTool(Tool):
    name = "write_file"
    description = "Create or overwrite a text file inside the Nexus workspace."
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Workspace-relative file path."},
            "content": {"type": "string", "description": "The text to write."},
            "append": {"type": "boolean", "description": "Append instead of overwriting (default false)."},
            "create_parents": {"type": "boolean", "description": "Create missing parent folders (default true)."},
        },
        "required": ["path", "content"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    category = "filesystem"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        relative = arguments["path"]
        content = arguments["content"]
        append = bool(arguments.get("append", False))
        create_parents = bool(arguments.get("create_parents", True))
        target = resolve_within(context.workspace_root, relative)
        if target.exists() and target.is_dir():
            raise ToolExecutionError(f"'{relative}' is a directory, not a file.")
        if create_parents:
            target.parent.mkdir(parents=True, exist_ok=True)
        mode = "a" if append else "w"
        try:
            with target.open(mode, encoding="utf-8") as handle:
                handle.write(content)
        except OSError as exc:
            raise ToolExecutionError(f"Could not write file: {exc}") from exc
        verb = "Appended to" if append else "Wrote"
        return ToolResult.success(
            f"{verb} {relative} ({len(content.encode('utf-8'))} bytes).",
            data={"path": relative, "bytes": len(content.encode("utf-8")), "append": append},
        )


class EditFileTool(Tool):
    name = "edit_file"
    description = "Replace an exact text snippet in a workspace file."
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Workspace-relative file path."},
            "old_string": {"type": "string", "description": "Text to find."},
            "new_string": {"type": "string", "description": "Replacement text."},
            "replace_all": {"type": "boolean", "description": "Replace every occurrence (default false)."},
        },
        "required": ["path", "old_string", "new_string"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    category = "filesystem"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        relative = arguments["path"]
        old = arguments["old_string"]
        new = arguments["new_string"]
        replace_all = bool(arguments.get("replace_all", False))
        if old == "":
            raise ToolValidationError("'old_string' must not be empty.")
        target = resolve_within(context.workspace_root, relative)
        if not target.exists() or not target.is_file():
            raise ToolExecutionError(f"File not found: {relative}")
        try:
            original = target.read_text(encoding="utf-8")
        except OSError as exc:
            raise ToolExecutionError(f"Could not read file: {exc}") from exc
        count = original.count(old)
        if count == 0:
            raise ToolExecutionError(f"'{old[:40]}' was not found in {relative}.")
        if count > 1 and not replace_all:
            raise ToolExecutionError(
                f"'{old[:40]}' appears {count} times; pass replace_all=true to replace all."
            )
        updated = original.replace(old, new) if replace_all else original.replace(old, new, 1)
        try:
            target.write_text(updated, encoding="utf-8")
        except OSError as exc:
            raise ToolExecutionError(f"Could not write file: {exc}") from exc
        replaced = count if replace_all else 1
        return ToolResult.success(
            f"Replaced {replaced} occurrence(s) in {relative}.",
            data={"path": relative, "replacements": replaced},
        )


class MakeDirTool(Tool):
    name = "make_dir"
    description = "Create a directory (and optionally its parents) inside the workspace."
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Workspace-relative directory path."},
            "parents": {"type": "boolean", "description": "Create missing parents (default true)."},
        },
        "required": ["path"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    category = "filesystem"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        relative = arguments["path"]
        parents = bool(arguments.get("parents", True))
        target = resolve_within(context.workspace_root, relative)
        if target.exists():
            if target.is_dir():
                return ToolResult.success(f"Directory already exists: {relative}.")
            raise ToolExecutionError(f"'{relative}' already exists and is a file.")
        try:
            target.mkdir(parents=parents, exist_ok=True)
        except OSError as exc:
            raise ToolExecutionError(f"Could not create directory: {exc}") from exc
        return ToolResult.success(f"Created directory {relative}.", data={"path": relative})


class MovePathTool(Tool):
    name = "move_path"
    description = "Move or rename a file/directory within the workspace."
    parameters = {
        "type": "object",
        "properties": {
            "source": {"type": "string", "description": "Workspace-relative source path."},
            "destination": {"type": "string", "description": "Workspace-relative destination path."},
            "overwrite": {"type": "boolean", "description": "Overwrite the destination if it exists (default false)."},
        },
        "required": ["source", "destination"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE
    category = "filesystem"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        source = resolve_within(context.workspace_root, arguments["source"])
        destination = resolve_within(context.workspace_root, arguments["destination"])
        overwrite = bool(arguments.get("overwrite", False))
        if not source.exists():
            raise ToolExecutionError(f"Source not found: {arguments['source']}")
        if destination.exists() and not overwrite:
            raise ToolExecutionError(
                f"Destination exists: {arguments['destination']} (pass overwrite=true to replace)."
            )
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            if destination.exists():
                if destination.is_dir() and not destination.is_symlink():
                    shutil.rmtree(destination)
                else:
                    destination.unlink()
            shutil.move(str(source), str(destination))
        except OSError as exc:
            raise ToolExecutionError(f"Could not move path: {exc}") from exc
        return ToolResult.success(
            f"Moved {arguments['source']} -> {arguments['destination']}.",
            data={"source": arguments["source"], "destination": arguments["destination"]},
        )

    def assess_risk(self, arguments: dict[str, Any], context: ToolContext) -> RiskAssessment:
        if arguments.get("overwrite"):
            return RiskAssessment.at_risk(
                "move_path with overwrite=true can destroy the existing destination."
            )
        return RiskAssessment.safe()


class DeleteFileTool(Tool):
    name = "delete_file"
    description = "Permanently delete a file inside the workspace."
    parameters = {
        "type": "object",
        "properties": {"path": {"type": "string", "description": "Workspace-relative file path."}},
        "required": ["path"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.HIGH
    category = "filesystem"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        relative = arguments["path"]
        target = resolve_within(context.workspace_root, relative)
        if not target.exists():
            raise ToolExecutionError(f"File not found: {relative}")
        if target.is_dir():
            raise ToolExecutionError(f"'{relative}' is a directory; use delete_dir.")
        try:
            target.unlink()
        except OSError as exc:
            raise ToolExecutionError(f"Could not delete file: {exc}") from exc
        return ToolResult.success(f"Deleted file {relative}.", data={"path": relative})

    def assess_risk(self, arguments: dict[str, Any], context: ToolContext) -> RiskAssessment:
        return RiskAssessment.at_risk(
            f"Deleting '{arguments.get('path')}' permanently removes a file."
        )


class DeleteDirTool(Tool):
    name = "delete_dir"
    description = "Delete a directory inside the workspace (recursively when requested)."
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Workspace-relative directory path."},
            "recursive": {"type": "boolean", "description": "Delete non-empty directories recursively (default false)."},
        },
        "required": ["path"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.HIGH
    category = "filesystem"

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        relative = arguments["path"]
        recursive = bool(arguments.get("recursive", False))
        target = resolve_within(context.workspace_root, relative)
        if not target.exists():
            raise ToolExecutionError(f"Directory not found: {relative}")
        if not target.is_dir():
            raise ToolExecutionError(f"'{relative}' is a file; use delete_file.")
        if target == Path(context.workspace_root).resolve():
            raise ToolExecutionError("Refusing to delete the workspace root.")
        try:
            if recursive:
                shutil.rmtree(target)
            else:
                target.rmdir()
        except OSError as exc:
            raise ToolExecutionError(
                f"Could not delete directory: {exc} (pass recursive=true for non-empty)."
            ) from exc
        return ToolResult.success(f"Deleted directory {relative}.", data={"path": relative})

    def assess_risk(self, arguments: dict[str, Any], context: ToolContext) -> RiskAssessment:
        return RiskAssessment.at_risk(
            f"Deleting directory '{arguments.get('path')}' permanently removes it."
        )


FILESYSTEM_TOOLS = (
    WriteFileTool,
    EditFileTool,
    MakeDirTool,
    MovePathTool,
    DeleteFileTool,
    DeleteDirTool,
)
