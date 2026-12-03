"""Phase 9: formats, Markdown parsing/rendering and the template catalog."""

from __future__ import annotations

import pytest

from core.documents import (
    DocumentKind,
    DocumentTemplate,
    blocks_to_html,
    blocks_to_markdown,
    document_from_template,
    format_from_path,
    format_names,
    get_template,
    kind_for,
    list_templates,
    markdown_to_text,
    parse_markdown,
    presentation_from_template,
    spreadsheet_from_template,
    template_names,
)
from core.documents.errors import UnsupportedDocumentError
from core.documents.schemas import BlockKind
from core.documents.schemas import DocumentFormat


# -- formats ---------------------------------------------------------------
@pytest.mark.parametrize(
    "name,fmt",
    [
        ("a.pdf", DocumentFormat.PDF),
        ("a.docx", DocumentFormat.DOCX),
        ("a.xlsx", DocumentFormat.XLSX),
        ("a.xlsm", DocumentFormat.XLSX),
        ("a.pptx", DocumentFormat.PPTX),
        ("a.csv", DocumentFormat.CSV),
        ("a.txt", DocumentFormat.TXT),
        ("a.md", DocumentFormat.MD),
        ("a.markdown", DocumentFormat.MD),
    ],
)
def test_format_from_path(name, fmt):
    assert format_from_path(name) is fmt


def test_format_from_path_unknown_raises():
    with pytest.raises(UnsupportedDocumentError):
        format_from_path("a.unknown")


def test_kind_for_groups_formats():
    assert kind_for(DocumentFormat.DOCX) is DocumentKind.DOCUMENT
    assert kind_for(DocumentFormat.PDF) is DocumentKind.DOCUMENT
    assert kind_for(DocumentFormat.XLSX) is DocumentKind.SPREADSHEET
    assert kind_for(DocumentFormat.CSV) is DocumentKind.SPREADSHEET
    assert kind_for(DocumentFormat.PPTX) is DocumentKind.PRESENTATION


def test_format_names():
    assert set(format_names()) == {"pdf", "docx", "xlsx", "pptx", "csv", "txt", "md"}


# -- markdown --------------------------------------------------------------
def test_parse_markdown_blocks():
    text = "# Title\n\nHello world.\n\n- one\n- two\n\n1. first\n\n> quoted\n\n```\ncode line\n```\n"
    blocks = parse_markdown(text)
    kinds = [b.kind for b in blocks]
    assert BlockKind.HEADING in kinds
    assert BlockKind.BULLET in kinds
    assert BlockKind.NUMBER in kinds
    assert BlockKind.QUOTE in kinds
    assert BlockKind.CODE in kinds
    assert blocks[0].text == "Title" and blocks[0].level == 1


def test_parse_markdown_table():
    text = "| Name | Score |\n| --- | --- |\n| Ana | 10 |\n| Ben | 8 |\n"
    blocks = parse_markdown(text)
    assert len(blocks) == 1
    assert blocks[0].kind is BlockKind.TABLE
    assert blocks[0].rows[0] == ["Name", "Score"]
    assert len(blocks[0].rows) == 3


def test_blocks_to_markdown_roundtrip():
    blocks = parse_markdown("# Title\n\nBody text.\n\n- item\n")
    rendered = blocks_to_markdown("Doc", blocks)
    assert "# Doc" in rendered
    assert "# Title" in rendered
    assert "- item" in rendered


def test_blocks_to_html_escapes():
    blocks = parse_markdown("# <script>\n")
    html = blocks_to_html("Safe", blocks)
    assert "<script>" not in html
    assert "&lt;script&gt;" in html
    assert html.startswith("<!doctype html>")


def test_markdown_to_text_flattens():
    text = "# Summary\n\nA sentence.\n\n| a | b |\n| --- | --- |\n| 1 | 2 |\n"
    flat = markdown_to_text(text)
    assert "SUMMARY" in flat  # headings upper-cased
    assert "A sentence." in flat
    assert "a  b" in flat  # table row flattened


# -- templates -------------------------------------------------------------
def test_template_names_and_listing():
    names = template_names()
    assert len(names) == 13
    assert {"report", "invoice", "budget", "pitch-deck"} <= set(names)

    documents = list_templates(kind=DocumentKind.DOCUMENT)
    assert {t.name for t in documents} == {"report", "letter", "invoice", "resume", "memo", "meeting-notes"}

    decks = list_templates(kind=DocumentKind.PRESENTATION)
    assert all(t.kind is DocumentKind.PRESENTATION for t in decks)


def test_get_template_unknown_raises():
    with pytest.raises(UnsupportedDocumentError):
        get_template("ghost")


def test_document_from_template_has_sections():
    template = get_template("report")
    content = document_from_template(template)
    assert content.title == "Report"
    assert len(content.blocks) == len(template.sections)


def test_spreadsheet_from_template_uses_columns():
    template = get_template("budget")
    content = spreadsheet_from_template(template)
    assert content.sheets
    assert content.sheets[0].rows[0] == template.columns


def test_presentation_from_template_uses_slide_titles():
    template = get_template("pitch-deck")
    content = presentation_from_template(template)
    assert len(content.slides) == len(template.slide_titles)


def test_document_template_model_defaults():
    template = DocumentTemplate(name="x", kind=DocumentKind.DOCUMENT, description="d")
    assert template.sections == [] and template.columns == []
