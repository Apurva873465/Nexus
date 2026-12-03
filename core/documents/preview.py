"""Document preview (Phase 9).

Turns any supported document into a text snippet and an HTML rendering so the
agent (or the future UI) can show what a file contains without opening it in a
heavyweight editor.
"""

from __future__ import annotations

import html
from pathlib import Path

from .markdown import blocks_to_html
from .readers import read_document
from .schemas import DocumentExtract, DocumentKind


def preview_document(
    path: Path | str,
    *,
    max_chars: int = 2000,
    save_html: Path | None = None,
) -> dict[str, object]:
    """Build a text + HTML preview of *path*; optionally write the HTML."""
    extract = read_document(path)
    text = extract.text.strip()
    snippet = text[: max(0, max_chars)]
    truncated = len(text) > len(snippet)
    html_doc = _render_html(extract)
    result: dict[str, object] = {
        "path": str(path),
        "format": extract.format.value,
        "kind": extract.kind.value,
        "title": extract.title,
        "text": snippet,
        "truncated": truncated,
        "characters": len(text),
    }
    if save_html is not None:
        save_html.parent.mkdir(parents=True, exist_ok=True)
        save_html.write_text(html_doc, encoding="utf-8")
        result["html_path"] = str(save_html)
    return result


def _render_html(extract: DocumentExtract) -> str:
    if extract.kind is DocumentKind.SPREADSHEET and extract.sheets:
        parts: list[str] = []
        for sheet in extract.sheets:
            rows = ""
            for index, row in enumerate(sheet.rows):
                tag = "th" if index == 0 else "td"
                cells = "".join(
                    f"<{tag}>{html.escape('' if c is None else str(c))}</{tag}>" for c in row
                )
                rows += f"<tr>{cells}</tr>"
            parts.append(f"<h2>{html.escape(sheet.name)}</h2><table>{rows}</table>")
        body = "\n".join(parts)
        return _page(extract.title, body)
    if extract.kind is DocumentKind.PRESENTATION and extract.slides:
        parts = []
        for index, slide in enumerate(extract.slides, start=1):
            bullets = "".join(f"<li>{html.escape(b)}</li>" for b in slide.bullets)
            parts.append(
                f"<section><h2>{index}. {html.escape(slide.title)}</h2><ul>{bullets}</ul></section>"
            )
        return _page(extract.title, "\n".join(parts))
    return blocks_to_html(extract.title, extract.blocks)


def _page(title: str, body: str) -> str:
    heading = html.escape(title) if title else "Document"
    return (
        "<!doctype html>\n<html><head><meta charset=\"utf-8\">"
        f"<title>{heading}</title></head><body>\n{body}\n</body></html>\n"
    )
