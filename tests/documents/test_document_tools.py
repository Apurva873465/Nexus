"""Phase 9: the document tools and their registration in the tool registry."""

from __future__ import annotations

import asyncio

import pytest

from core.tools import build_registry
from core.tools.base import ToolContext
from core.tools.documents import (
    DOCUMENT_TOOLS,
    ConvertDocumentTool,
    CreateDocumentTool,
    CreatePresentationTool,
    CreateSpreadsheetTool,
    DocumentStatusTool,
    ExportMarkdownTool,
    InspectDocumentTool,
    ListDocumentTemplatesTool,
    PreviewDocumentTool,
    ReadDocumentTool,
    SummarizeDocumentTool,
    VerifyDocumentTool,
)
from core.tools.errors import ToolExecutionError, ToolValidationError


# -- registration ----------------------------------------------------------
def test_document_tools_registered() -> None:
    registry = build_registry()
    documents = registry.by_category("document")
    assert len(documents) == len(DOCUMENT_TOOLS) == 12
    assert {
        "document_status",
        "create_document",
        "create_spreadsheet",
        "create_presentation",
        "convert_document",
    } <= set(documents)


def test_document_tools_carry_run_timeout_and_category() -> None:
    registry = build_registry()
    assert registry.get("create_document").run_timeout == 300.0
    assert registry.get("document_status").category == "document"


# -- status / catalog ------------------------------------------------------
def test_document_status_tool(document_context) -> None:
    result = asyncio.run(DocumentStatusTool().run({}, document_context))
    assert result.ok
    assert result.data["available"] is True
    assert "docx" in result.data["engine"]["formats"]


def test_list_document_templates_tool(document_context) -> None:
    result = asyncio.run(ListDocumentTemplatesTool().run({}, document_context))
    assert result.ok
    names = {t["name"] for t in result.data["templates"]}
    assert {"report", "budget", "pitch-deck"} <= names


def test_list_document_templates_filter(document_context) -> None:
    result = asyncio.run(
        ListDocumentTemplatesTool().run({"kind": "spreadsheet"}, document_context)
    )
    assert result.ok
    assert result.data["templates"]
    assert all(t["kind"] == "spreadsheet" for t in result.data["templates"])


# -- creation --------------------------------------------------------------
def test_create_document_tool(document_context) -> None:
    result = asyncio.run(
        CreateDocumentTool().run(
            {
                "output": "report.docx",
                "title": "Report",
                "content": "# Summary\n\nRevenue rose.\n\n- North\n- South",
            },
            document_context,
        )
    )
    assert result.ok
    assert result.data["format"] == "docx"
    assert (document_context.workspace_root / "report.docx").exists()


def test_create_document_tool_from_template(document_context) -> None:
    result = asyncio.run(
        CreateDocumentTool().run(
            {"output": "invoice.docx", "template": "invoice"}, document_context
        )
    )
    assert result.ok
    assert result.data["format"] == "docx"


def test_create_document_tool_requires_content(document_context) -> None:
    with pytest.raises(ToolValidationError):
        asyncio.run(CreateDocumentTool().run({"output": "empty.docx"}, document_context))


def test_create_spreadsheet_tool(document_context) -> None:
    result = asyncio.run(
        CreateSpreadsheetTool().run(
            {
                "output": "budget.xlsx",
                "title": "Budget",
                "columns": ["Category", "Amount"],
                "rows": [["Rent", "1200"], ["Food", "400"]],
            },
            document_context,
        )
    )
    assert result.ok
    assert result.data["format"] == "xlsx"
    assert result.data["sheets"] == 1


def test_create_spreadsheet_tool_from_template(document_context) -> None:
    result = asyncio.run(
        CreateSpreadsheetTool().run(
            {"output": "budget2.xlsx", "template": "budget"}, document_context
        )
    )
    assert result.ok


def test_create_presentation_tool(document_context) -> None:
    result = asyncio.run(
        CreatePresentationTool().run(
            {
                "output": "deck.pptx",
                "title": "Pitch",
                "slides": [
                    {"title": "Problem", "bullets": ["Pain"]},
                    {"title": "Solution", "bullets": ["Fix"], "notes": "Slow down."},
                ],
            },
            document_context,
        )
    )
    assert result.ok
    assert result.data["format"] == "pptx"
    assert result.data["slides"] == 3  # cover + two slides


def test_create_presentation_tool_from_template(document_context) -> None:
    result = asyncio.run(
        CreatePresentationTool().run(
            {"output": "pitch.pptx", "template": "pitch-deck"},
            document_context,
        )
    )
    assert result.ok
    assert result.data["slides"] == 9  # cover + eight template slides


# -- reading / preview / summarise / verify --------------------------------
def _make_docx(context: ToolContext, name: str = "doc.docx") -> None:
    asyncio.run(
        CreateDocumentTool().run(
            {
                "output": name,
                "title": "Doc",
                "content": "# Heading\n\nFirst sentence here. Second sentence follows.",
            },
            context,
        )
    )


def test_inspect_document_tool(document_context) -> None:
    _make_docx(document_context)
    result = asyncio.run(InspectDocumentTool().run({"path": "doc.docx"}, document_context))
    assert result.ok
    assert result.data["format"] == "docx"
    assert result.data["kind"] == "document"


def test_read_document_tool(document_context) -> None:
    _make_docx(document_context)
    result = asyncio.run(ReadDocumentTool().run({"path": "doc.docx"}, document_context))
    assert result.ok
    assert "First sentence" in result.data["text"]


def test_summarize_document_tool(document_context) -> None:
    _make_docx(document_context)
    result = asyncio.run(
        SummarizeDocumentTool().run({"path": "doc.docx", "sentences": 2}, document_context)
    )
    assert result.ok
    assert result.data["summary"]


def test_preview_document_tool(document_context) -> None:
    _make_docx(document_context)
    result = asyncio.run(
        PreviewDocumentTool().run({"path": "doc.docx", "max_chars": 100}, document_context)
    )
    assert result.ok
    assert result.data["text"]


def test_verify_document_tool(document_context) -> None:
    _make_docx(document_context)
    result = asyncio.run(VerifyDocumentTool().run({"path": "doc.docx"}, document_context))
    assert result.ok
    assert result.data["ok"] is True


# -- conversion / export ---------------------------------------------------
def test_convert_document_tool(document_context) -> None:
    _make_docx(document_context, "src.docx")
    result = asyncio.run(
        ConvertDocumentTool().run(
            {"input": "src.docx", "output": "converted.pdf"}, document_context
        )
    )
    assert result.ok
    assert result.data["target_format"] == "pdf"
    assert (document_context.workspace_root / "converted.pdf").exists()


def test_export_markdown_tool(document_context) -> None:
    result = asyncio.run(
        ExportMarkdownTool().run(
            {"content": "# Title\n\nBody text.", "output": "export.md", "title": "Title"},
            document_context,
        )
    )
    assert result.ok
    assert "# Title" in (document_context.workspace_root / "export.md").read_text(encoding="utf-8")


# -- guardrails ------------------------------------------------------------
def test_document_tool_blocks_escape(document_context) -> None:
    with pytest.raises(ToolExecutionError):
        asyncio.run(InspectDocumentTool().run({"path": "../../secret.docx"}, document_context))


def test_document_tool_without_studio_raises(tmp_path) -> None:
    context = ToolContext(workspace_root=tmp_path, metadata={})
    with pytest.raises(ToolExecutionError):
        asyncio.run(DocumentStatusTool().run({}, context))
