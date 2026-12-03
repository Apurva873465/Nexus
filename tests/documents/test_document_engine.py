"""Phase 9: the document engine (create/read/convert/verify/summarise)."""

from __future__ import annotations

import pytest

from core.documents import (
    DocumentContent,
    DocumentFormat,
    DocumentKind,
    PresentationContent,
    SheetData,
    SlideData,
    SpreadsheetContent,
)
from core.documents.errors import (
    DocumentConversionError,
    DocumentNotFoundError,
    UnsupportedDocumentError,
)
from core.documents.schemas import Block, BlockKind


def _sample_document() -> DocumentContent:
    return DocumentContent(
        title="Quarterly Report",
        subtitle="Q3",
        author="Nexus",
        blocks=[
            Block(kind=BlockKind.HEADING, text="Summary", level=1),
            Block(kind=BlockKind.PARAGRAPH, text="Revenue grew steadily this quarter."),
            Block(kind=BlockKind.BULLET, text="North region led growth."),
            Block(kind=BlockKind.BULLET, text="Churn fell slightly."),
            Block(
                kind=BlockKind.TABLE,
                rows=[["Region", "Revenue"], ["North", "1200"], ["South", "800"]],
            ),
        ],
    )


def test_engine_available(engine):
    assert engine.available is True


def test_status_lists_formats_and_templates(engine):
    status = engine.status()
    assert status["available"] is True
    assert set(status["formats"]) == {"pdf", "docx", "xlsx", "pptx", "csv", "txt", "md"}
    assert "report" in status["templates"]
    assert status["libraries"]["docx"]["available"] is True


def test_create_and_inspect_docx(engine, tmp_path):
    target = tmp_path / "outputs" / "documents" / "report.docx"
    info = engine.create_document(target, _sample_document())
    assert target.exists()
    assert info.format is DocumentFormat.DOCX
    assert info.kind is DocumentKind.DOCUMENT
    assert info.size_bytes > 0
    assert info.title == "Summary"  # first heading-extracted title
    assert info.words and info.words > 0


def test_create_and_inspect_pdf(engine, tmp_path):
    target = tmp_path / "outputs" / "documents" / "report.pdf"
    info = engine.create_document(target, _sample_document())
    assert target.exists()
    assert info.format is DocumentFormat.PDF
    assert info.pages == 1


def test_create_text_and_markdown(engine, tmp_path):
    txt = tmp_path / "outputs" / "documents" / "note.txt"
    md = tmp_path / "outputs" / "documents" / "note.md"
    engine.create_document(txt, _sample_document())
    engine.create_document(md, _sample_document())
    assert txt.read_text(encoding="utf-8").strip()
    md_text = md.read_text(encoding="utf-8")
    assert "# Quarterly Report" in md_text
    assert "| Region | Revenue |" in md_text


def test_read_docx_roundtrip(engine, tmp_path):
    target = tmp_path / "outputs" / "documents" / "roundtrip.docx"
    engine.create_document(target, _sample_document())
    extract = engine.read(target)
    assert extract.kind is DocumentKind.DOCUMENT
    assert "Revenue grew steadily" in extract.text
    assert any(block.kind is BlockKind.HEADING for block in extract.blocks)


def test_create_spreadsheet_xlsx(engine, tmp_path):
    target = tmp_path / "outputs" / "documents" / "budget.xlsx"
    content = SpreadsheetContent(
        title="Budget",
        sheets=[
            SheetData(
                name="Budget",
                header=True,
                rows=[["Category", "Amount"], ["Rent", 1200], ["Food", 400]],
            )
        ],
    )
    info = engine.create_spreadsheet(target, content)
    assert target.exists()
    assert info.format is DocumentFormat.XLSX
    assert info.kind is DocumentKind.SPREADSHEET
    assert info.sheets == 1

    extract = engine.read(target)
    assert extract.sheets and extract.sheets[0].rows[0][0] == "Category"


def test_create_spreadsheet_csv(engine, tmp_path):
    target = tmp_path / "outputs" / "documents" / "data.csv"
    content = SpreadsheetContent(
        sheets=[SheetData(rows=[["a", "b"], ["1", "2"]])]
    )
    info = engine.create_spreadsheet(target, content)
    assert target.exists()
    assert info.format is DocumentFormat.CSV
    assert "a,b" in target.read_text(encoding="utf-8")


def test_create_presentation_pptx(engine, tmp_path):
    target = tmp_path / "outputs" / "presentations" / "deck.pptx"
    content = PresentationContent(
        title="Pitch",
        subtitle="Seed round",
        slides=[
            SlideData(title="Problem", bullets=["Pain point"], notes="Talk slowly."),
            SlideData(title="Solution", bullets=["Our fix"]),
        ],
    )
    info = engine.create_presentation(target, content)
    assert target.exists()
    assert info.format is DocumentFormat.PPTX
    assert info.kind is DocumentKind.PRESENTATION
    assert info.slides == 3  # cover + two content slides

    extract = engine.read(target)
    assert len(extract.slides) == 3


def test_convert_markdown_to_pdf(engine, tmp_path):
    md = tmp_path / "outputs" / "documents" / "source.md"
    engine.create_document(md, _sample_document())
    pdf = tmp_path / "outputs" / "documents" / "source.pdf"
    result = engine.convert(md, pdf)
    assert result.target_format is DocumentFormat.PDF
    assert result.size_bytes > 0
    assert pdf.exists()


def test_convert_cross_family_rejected(engine, tmp_path):
    md = tmp_path / "outputs" / "documents" / "source.md"
    engine.create_document(md, _sample_document())
    with pytest.raises(DocumentConversionError):
        engine.convert(md, tmp_path / "outputs" / "documents" / "source.xlsx")


def test_summarize_document(engine, tmp_path):
    md = tmp_path / "outputs" / "documents" / "long.md"
    body = " ".join(f"Point {i} explains something useful." for i in range(20))
    engine.create_document(
        md, DocumentContent(title="Long", blocks=[Block(text=body)])
    )
    result = engine.summarize(md, sentences=3)
    assert result.summary
    assert result.word_count > 0
    assert result.source_word_count >= result.word_count


def test_preview_document(engine, tmp_path):
    md = tmp_path / "outputs" / "documents" / "preview.md"
    engine.create_document(md, _sample_document())
    preview = engine.preview(md, max_chars=200)
    assert "Quarterly Report" in preview["text"]
    assert preview["characters"] <= 200


def test_verify_produced_file(engine, tmp_path):
    target = tmp_path / "outputs" / "documents" / "verify.docx"
    engine.create_document(target, _sample_document())
    result = engine.verify(target)
    assert result.ok is True
    assert not result.problems


def test_verify_missing_file(engine, tmp_path):
    result = engine.verify(tmp_path / "outputs" / "documents" / "ghost.docx")
    assert result.ok is False
    assert result.problems


def test_inspect_unknown_extension_raises(engine, tmp_path):
    target = tmp_path / "outputs" / "documents" / "file.xyz"
    target.write_text("content", encoding="utf-8")
    with pytest.raises(UnsupportedDocumentError):
        engine.inspect(target)


def test_read_missing_file_raises(engine, tmp_path):
    with pytest.raises(DocumentNotFoundError):
        engine.read(tmp_path / "outputs" / "documents" / "nope.docx")
