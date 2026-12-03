"""Document & productivity tools (Phase 9).

These tools expose the Phase 9 document studio to the agent and the API. Every
call goes through the same Phase 5 :class:`~core.execution.runner.ToolRunner`
pipeline (validate -> risk -> policy -> approval -> execute -> audit), so
document work is governed exactly like every other capability.

Reading, inspecting, summarising and verifying are SAFE; anything that writes,
converts or exports a document is MODERATE. Inputs and outputs are resolved
inside the workspace; a path that escapes it is rejected.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Any

from ..permissions.base import PermissionLevel
from .base import Tool, ToolContext, ToolResult
from .errors import ToolExecutionError, ToolValidationError
from .paths import resolve_within

if TYPE_CHECKING:  # pragma: no cover - typing only
    from ..documents.studio import DocumentStudio


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _studio(context: ToolContext) -> "DocumentStudio":
    runtime = context.metadata.get("runtime")
    studio = getattr(runtime, "documents", None) if runtime is not None else None
    if studio is None:
        raise ToolExecutionError("The document studio is not available for this run.")
    if not studio.available:
        raise ToolExecutionError("The document engine libraries are not available.")
    return studio


def _resolve(context: ToolContext, value: str, *, must_exist: bool = False) -> Path:
    """Resolve a workspace-relative (or in-workspace absolute) path."""
    root = Path(context.workspace_root).resolve()
    candidate = Path(str(value))
    if candidate.is_absolute():
        try:
            candidate.resolve().relative_to(root)
        except (ValueError, OSError) as exc:
            raise ToolValidationError(
                f"Path '{value}' is outside the Nexus workspace."
            ) from exc
        target = candidate.resolve()
    else:
        target = resolve_within(root, candidate)
    if must_exist and not target.exists():
        raise ToolExecutionError(f"File not found: {value}")
    return target


def _output(context: ToolContext, value: str | None, *, kind: str, default_name: str) -> Path:
    if value:
        return _resolve(context, value)
    out_dir = Path(context.workspace_root) / "outputs" / kind
    out_dir.mkdir(parents=True, exist_ok=True)
    return out_dir / default_name


def _slug(text: str, *, fallback: str = "document") -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", str(text).strip().lower()).strip("-")
    return (slug or fallback)[:48]


def _relative(context: ToolContext, path: Path | str) -> str:
    candidate = Path(path)
    try:
        return str(candidate.relative_to(Path(context.workspace_root).resolve()))
    except ValueError:
        return str(candidate)


def _parse_format(value: str | None, *, default: str | None = None):
    from ..documents.schemas import DocumentFormat

    raw = value or default
    if not raw:
        return None
    try:
        return DocumentFormat(str(raw).strip().lower())
    except ValueError as exc:
        allowed = ", ".join(f.value for f in DocumentFormat)
        raise ToolValidationError(f"Unknown document format '{value}'. Allowed: {allowed}") from exc


def _as_blocks(content: str) -> list:
    from ..documents.markdown import parse_markdown

    return parse_markdown(content)


class _DocumentTool(Tool):
    """Shared base for document tools."""

    category = "document"
    run_timeout = 300.0


# --------------------------------------------------------------------------
# status / catalog (read-only)
# --------------------------------------------------------------------------
class DocumentStatusTool(_DocumentTool):
    name = "document_status"
    description = (
        "Report the document engine diagnostics: available formats, their "
        "libraries (python-docx/openpyxl/python-pptx/ReportLab/pypdf), templates "
        "and the output directory."
    )
    parameters = {"type": "object", "properties": {}, "additionalProperties": False}
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        status = studio.status()
        engine = status["engine"]
        available = [name for name, entry in engine["libraries"].items() if entry["available"]]
        missing = [name for name, entry in engine["libraries"].items() if not entry["available"]]
        lines = [
            f"Document engine: {'available' if status['available'] else 'unavailable'}",
            "Formats: " + ", ".join(engine["formats"]),
            "Ready: " + (", ".join(available) or "none"),
        ]
        if missing:
            lines.append("Missing libraries: " + ", ".join(missing))
        lines.append("Templates: " + ", ".join(engine["templates"]))
        lines.append(f"Outputs: {engine['outputs']}")
        return ToolResult.success("\n".join(lines), data=status)


class ListDocumentTemplatesTool(_DocumentTool):
    name = "list_document_templates"
    description = "List the built-in document/spreadsheet/presentation templates."
    parameters = {
        "type": "object",
        "properties": {
            "kind": {
                "type": "string",
                "enum": ["document", "spreadsheet", "presentation"],
                "description": "Only list templates of this kind.",
            }
        },
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..documents.schemas import DocumentKind
        from ..documents.templates import list_templates

        _studio(context)
        kind = arguments.get("kind")
        templates = list_templates(kind=DocumentKind(kind) if kind else None)
        lines = [f"- {t.name} [{t.kind.value}]: {t.description}" for t in templates]
        return ToolResult.success(
            "Document templates:\n" + "\n".join(lines),
            data={"templates": [t.model_dump(mode="json") for t in templates]},
        )


class InspectDocumentTool(_DocumentTool):
    name = "inspect_document"
    description = (
        "Inspect a document's metadata: format, kind, size, title, pages/slides/"
        "sheets and word count."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Workspace-relative document path."},
        },
        "required": ["path"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        target = _resolve(context, arguments["path"], must_exist=True)
        info = studio.engine.inspect(target)
        data = info.model_dump(mode="json")
        lines = [
            f"{info.path}: {info.format.value} ({info.kind.value})",
            f"  size: {info.size_bytes} bytes",
            f"  title: {info.title or '(none)'}",
        ]
        for label, value in (("pages", info.pages), ("slides", info.slides), ("sheets", info.sheets)):
            if value is not None:
                lines.append(f"  {label}: {value}")
        if info.words is not None:
            lines.append(f"  words: {info.words}")
        return ToolResult.success("\n".join(lines), data=data)


class ReadDocumentTool(_DocumentTool):
    name = "read_document"
    description = (
        "Read a document and extract its text and structure (PDF, DOCX, XLSX, "
        "PPTX, CSV, TXT, Markdown)."
    )
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Workspace-relative document path."},
            "max_chars": {"type": "integer", "description": "Truncate the text to this many characters."},
        },
        "required": ["path"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        target = _resolve(context, arguments["path"], must_exist=True)
        extract = studio.engine.read(target)
        text = extract.text
        max_chars = arguments.get("max_chars")
        if max_chars is not None:
            text = text[: max(0, int(max_chars))]
        data = extract.model_dump(mode="json")
        data["text"] = text
        lines = [f"{extract.path}: {extract.format.value} ({extract.kind.value})"]
        if extract.title:
            lines.append(f"title: {extract.title}")
        if extract.blocks:
            lines.append(f"blocks: {len(extract.blocks)}")
        if extract.sheets:
            lines.append(f"sheets: {len(extract.sheets)}")
        if extract.slides:
            lines.append(f"slides: {len(extract.slides)}")
        lines.append("---")
        lines.append(text)
        return ToolResult.success("\n".join(lines), data=data)


class SummarizeDocumentTool(_DocumentTool):
    name = "summarize_document"
    description = "Produce an extractive summary of a document (offline, no model needed)."
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Workspace-relative document path."},
            "sentences": {"type": "integer", "description": "Number of sentences to keep (default 5)."},
        },
        "required": ["path"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        target = _resolve(context, arguments["path"], must_exist=True)
        result = studio.engine.summarize(target, sentences=int(arguments.get("sentences", 5)))
        return ToolResult.success(
            f"Summary ({result.word_count} words from {result.source_word_count}):\n{result.summary}",
            data=result.model_dump(mode="json"),
        )


class PreviewDocumentTool(_DocumentTool):
    name = "preview_document"
    description = "Build a text (and optional saved HTML) preview of a document."
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Workspace-relative document path."},
            "max_chars": {"type": "integer", "description": "Max characters in the text snippet (default 2000)."},
            "save_html": {"type": "boolean", "description": "Also write an .html preview next to the file."},
            "html_output": {"type": "string", "description": "Workspace-relative path for the saved HTML."},
        },
        "required": ["path"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        target = _resolve(context, arguments["path"], must_exist=True)
        html_path = None
        if arguments.get("save_html") or arguments.get("html_output"):
            default_html = target.with_suffix(".preview.html")
            html_path = (
                _resolve(context, arguments["html_output"])
                if arguments.get("html_output")
                else default_html
            )
        result = studio.engine.preview(
            target, max_chars=int(arguments.get("max_chars", 2000)), save_html=html_path
        )
        lines = [f"Preview of {target.name} ({result['characters']} chars)"]
        if html_path:
            lines.append(f"HTML: {_relative(context, html_path)}")
        lines.append("---")
        lines.append(str(result["text"]))
        return ToolResult.success("\n".join(lines), data=result)


# --------------------------------------------------------------------------
# creation
# --------------------------------------------------------------------------
class CreateDocumentTool(_DocumentTool):
    name = "create_document"
    description = (
        "Create a rich document (docx/pdf/txt/md) from Markdown content and/or a "
        "template, then verify the output."
    )
    parameters = {
        "type": "object",
        "properties": {
            "output": {"type": "string", "description": "Workspace-relative output path."},
            "format": {"type": "string", "enum": ["docx", "pdf", "txt", "md"], "description": "Output format."},
            "title": {"type": "string", "description": "Document title."},
            "subtitle": {"type": "string", "description": "Optional subtitle."},
            "author": {"type": "string", "description": "Optional author."},
            "content": {"type": "string", "description": "Markdown body (headings, lists, tables, code)."},
            "template": {"type": "string", "description": "Template name to start from (e.g. report, invoice)."},
        },
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..documents.schemas import DocumentContent, DocumentFormat

        studio = _studio(context)
        fmt = _parse_format(arguments.get("format"))
        output = _output(
            context,
            arguments.get("output"),
            kind="documents",
            default_name=f"{_slug(arguments.get('title') or 'document')}-{uuid.uuid4().hex[:6]}.{(fmt.value if fmt else 'docx')}",
        )
        if fmt is None:
            fmt = _parse_format(output.suffix.lstrip("."), default="docx")
        blocks = []
        title = arguments.get("title", "")
        template_name = arguments.get("template")
        if template_name:
            template = studio.engine.template(template_name)
            blocks = [b.model_copy(deep=True) for b in template.sections]
            title = title or template.title
        if arguments.get("content"):
            blocks.extend(_as_blocks(arguments["content"]))
        if not blocks:
            raise ToolValidationError("Provide 'content' and/or a 'template' that has body sections.")
        content = DocumentContent(
            title=title, subtitle=arguments.get("subtitle", ""), author=arguments.get("author", ""), blocks=blocks
        )
        info = studio.engine.create_document(output, content, fmt=DocumentFormat(fmt.value))
        return ToolResult.success(
            f"Created {info.format.value} -> {_relative(context, output)} "
            f"({info.size_bytes} bytes, {len(blocks)} block(s)).",
            data=info.model_dump(mode="json"),
        )


class CreateSpreadsheetTool(_DocumentTool):
    name = "create_spreadsheet"
    description = "Create a spreadsheet (xlsx/csv) from sheets/rows and/or a template, then verify it."
    parameters = {
        "type": "object",
        "properties": {
            "output": {"type": "string", "description": "Workspace-relative output path."},
            "format": {"type": "string", "enum": ["xlsx", "csv"], "description": "Output format."},
            "title": {"type": "string", "description": "Workbook title."},
            "template": {"type": "string", "description": "Template name (e.g. budget, inventory)."},
            "columns": {
                "type": "array",
                "items": {"type": "string"},
                "description": "Header row (used with 'rows' when no sheet/template is given).",
            },
            "rows": {
                "type": "array",
                "items": {"type": "array", "items": {"type": "string"}},
                "description": "Data rows for a single sheet.",
            },
            "sheets": {
                "type": "array",
                "description": "One or more sheets: {name, rows, header}.",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "header": {"type": "boolean"},
                        "rows": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
                    },
                    "required": ["rows"],
                },
            },
        },
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..documents.schemas import DocumentFormat, SheetData, SpreadsheetContent
        from ..documents.templates import spreadsheet_from_template

        studio = _studio(context)
        fmt = _parse_format(arguments.get("format"))
        output = _output(
            context,
            arguments.get("output"),
            kind="documents",
            default_name=f"{_slug(arguments.get('title') or 'spreadsheet')}-{uuid.uuid4().hex[:6]}.{(fmt.value if fmt else 'xlsx')}",
        )
        if fmt is None:
            fmt = _parse_format(output.suffix.lstrip("."), default="xlsx")

        if arguments.get("sheets"):
            sheets = [
                SheetData(
                    name=str(sheet.get("name", f"Sheet{index + 1}")),
                    header=bool(sheet.get("header", True)),
                    rows=[[_cell(c) for c in row] for row in sheet.get("rows", [])],
                )
                for index, sheet in enumerate(arguments["sheets"])
            ]
            content = SpreadsheetContent(title=arguments.get("title", ""), sheets=sheets)
        elif arguments.get("template"):
            template = studio.engine.template(arguments["template"])
            rows = [[_cell(c) for c in row] for row in arguments.get("rows", [])] or None
            content = spreadsheet_from_template(template, title=arguments.get("title", ""), rows=rows)
        elif arguments.get("rows") is not None:
            body: list[list[Any]] = []
            if arguments.get("columns"):
                body.append([str(c) for c in arguments["columns"]])
            body.extend([[_cell(c) for c in row] for row in arguments["rows"]])
            content = SpreadsheetContent(
                title=arguments.get("title", ""),
                sheets=[SheetData(name=_slug(arguments.get("title") or "Sheet1", fallback="Sheet1")[:31], rows=body)],
            )
        else:
            raise ToolValidationError("Provide 'sheets', 'template', or 'rows' (+ optional 'columns').")

        info = studio.engine.create_spreadsheet(output, content, fmt=DocumentFormat(fmt.value))
        return ToolResult.success(
            f"Created {info.format.value} -> {_relative(context, output)} ({info.size_bytes} bytes).",
            data=info.model_dump(mode="json"),
        )


class CreatePresentationTool(_DocumentTool):
    name = "create_presentation"
    description = "Create a PowerPoint deck (pptx) from slides and/or a template, then verify it."
    parameters = {
        "type": "object",
        "properties": {
            "output": {"type": "string", "description": "Workspace-relative output path."},
            "title": {"type": "string", "description": "Deck title (cover slide)."},
            "subtitle": {"type": "string", "description": "Cover subtitle."},
            "author": {"type": "string", "description": "Optional author."},
            "template": {"type": "string", "description": "Template name (e.g. pitch-deck)."},
            "slides": {
                "type": "array",
                "description": "Slides: {title, subtitle, bullets, notes}.",
                "items": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "subtitle": {"type": "string"},
                        "bullets": {"type": "array", "items": {"type": "string"}},
                        "notes": {"type": "string"},
                    },
                },
            },
        },
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..documents.schemas import PresentationContent, SlideData
        from ..documents.templates import presentation_from_template

        studio = _studio(context)
        output = _output(
            context,
            arguments.get("output"),
            kind="presentations",
            default_name=f"{_slug(arguments.get('title') or 'presentation')}-{uuid.uuid4().hex[:6]}.pptx",
        )
        slides = None
        if arguments.get("slides"):
            slides = [
                SlideData(
                    title=str(slide.get("title", "")),
                    subtitle=str(slide.get("subtitle", "")),
                    bullets=[str(b) for b in slide.get("bullets", [])],
                    notes=str(slide.get("notes", "")),
                )
                for slide in arguments["slides"]
            ]
        if slides is None and arguments.get("template"):
            template = studio.engine.template(arguments["template"])
            content = presentation_from_template(
                template,
                title=arguments.get("title", ""),
                subtitle=arguments.get("subtitle", ""),
                slides=slides,
            )
        elif slides is not None:
            content = PresentationContent(
                title=arguments.get("title", ""),
                subtitle=arguments.get("subtitle", ""),
                author=arguments.get("author", ""),
                slides=slides,
            )
        else:
            raise ToolValidationError("Provide 'slides' and/or a 'template'.")
        info = studio.engine.create_presentation(output, content)
        return ToolResult.success(
            f"Created pptx -> {_relative(context, output)} ({info.size_bytes} bytes, {info.slides} slide(s)).",
            data=info.model_dump(mode="json"),
        )


class ConvertDocumentTool(_DocumentTool):
    name = "convert_document"
    description = "Convert a document between formats within its family (pdf/docx/txt/md or xlsx/csv)."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string", "description": "Workspace-relative source document."},
            "output": {"type": "string", "description": "Workspace-relative output path."},
            "format": {"type": "string", "description": "Target format (defaults to the output extension)."},
        },
        "required": ["input"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        source = _resolve(context, arguments["input"], must_exist=True)
        target_fmt = _parse_format(arguments.get("format"))
        if arguments.get("output"):
            output = _resolve(context, arguments["output"])
        else:
            ext = target_fmt.value if target_fmt else "pdf"
            output = _output(
                context,
                None,
                kind="documents",
                default_name=f"{source.stem}-converted.{ext}",
            )
        if target_fmt is None:
            target_fmt = _parse_format(output.suffix.lstrip("."))
        result = studio.engine.convert(source, output, target_format=target_fmt)
        return ToolResult.success(
            f"Converted {result.source_format.value} -> {result.target_format.value} at "
            f"{_relative(context, output)} ({result.size_bytes} bytes).",
            data=result.model_dump(mode="json"),
        )


class ExportMarkdownTool(_DocumentTool):
    name = "export_markdown"
    description = "Export a document (or raw content) as a Markdown file."
    parameters = {
        "type": "object",
        "properties": {
            "input": {"type": "string", "description": "Workspace-relative source document."},
            "content": {"type": "string", "description": "Markdown content to write directly."},
            "title": {"type": "string", "description": "Optional title."},
            "output": {"type": "string", "description": "Workspace-relative .md output path."},
        },
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.MODERATE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        from ..documents.schemas import DocumentContent

        studio = _studio(context)
        if not arguments.get("input") and not arguments.get("content"):
            raise ToolValidationError("Provide either 'input' (a document) or 'content' (Markdown).")
        output = _output(
            context,
            arguments.get("output"),
            kind="documents",
            default_name=f"{_slug(arguments.get('title') or 'export')}-{uuid.uuid4().hex[:6]}.md",
        )
        if arguments.get("content"):
            content = DocumentContent(title=arguments.get("title", ""), blocks=_as_blocks(arguments["content"]))
            info = studio.engine.export_markdown(output, content=content, title=arguments.get("title", ""))
        else:
            source = _resolve(context, arguments["input"], must_exist=True)
            info = studio.engine.export_markdown(output, source=source, title=arguments.get("title", ""))
        return ToolResult.success(
            f"Exported Markdown -> {_relative(context, output)} ({info.size_bytes} bytes).",
            data=info.model_dump(mode="json"),
        )


class VerifyDocumentTool(_DocumentTool):
    name = "verify_document"
    description = "Verify a produced document opens, is non-empty and matches its claimed format."
    parameters = {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Workspace-relative document path."},
        },
        "required": ["path"],
        "additionalProperties": False,
    }
    permission_level = PermissionLevel.SAFE

    async def run(self, arguments: dict[str, Any], context: ToolContext) -> ToolResult:
        studio = _studio(context)
        target = _resolve(context, arguments["path"])
        result = studio.engine.verify(target)
        if result.ok:
            output = f"Verified {target.name}: {result.format.value}, {result.size_bytes} bytes ({', '.join(result.checks)})."
        else:
            output = f"Verification FAILED for {target.name}: " + "; ".join(result.problems)
        return ToolResult.success(output, data=result.model_dump(mode="json"))


# --------------------------------------------------------------------------
# module-level helpers
# --------------------------------------------------------------------------
def _cell(value: Any) -> Any:
    """Keep numbers numeric so spreadsheets compute; leave formulas intact."""
    if isinstance(value, (int, float)) or value is None:
        return value
    text = str(value)
    stripped = text.strip()
    if stripped.startswith("="):
        return stripped
    try:
        number = float(stripped)
    except ValueError:
        return text
    return int(number) if number.is_integer() else number


DOCUMENT_TOOLS = (
    DocumentStatusTool,
    ListDocumentTemplatesTool,
    InspectDocumentTool,
    ReadDocumentTool,
    SummarizeDocumentTool,
    PreviewDocumentTool,
    CreateDocumentTool,
    CreateSpreadsheetTool,
    CreatePresentationTool,
    ConvertDocumentTool,
    ExportMarkdownTool,
    VerifyDocumentTool,
)
