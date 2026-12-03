"""Markdown parsing and rendering for the document studio (Phase 9).

A deliberately small Markdown subset is enough for the agent's documents:
headings, paragraphs, bullet/numbered lists, fenced code, block quotes and
pipe tables. :func:`parse_markdown` turns text into structured
:class:`~core.documents.schemas.Block` objects (used by the DOCX/PDF writers),
and :func:`blocks_to_markdown` / :func:`markdown_to_html` render the other way.
"""

from __future__ import annotations

import html
import re

from .schemas import Block, BlockKind

_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_BULLET = re.compile(r"^[-*+]\s+(.*)$")
_NUMBER = re.compile(r"^\d+[.)]\s+(.*)$")
_QUOTE = re.compile(r"^>\s?(.*)$")
_FENCE = re.compile(r"^```(.*)$")
_TABLE_SEP = re.compile(r"^\|?[\s:|-]+\|?$")


def _split_row(line: str) -> list[str]:
    cells = line.strip().strip("|").split("|")
    return [c.strip() for c in cells]


def parse_markdown(text: str) -> list[Block]:
    """Parse the supported Markdown subset into ordered blocks."""
    blocks: list[Block] = []
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    paragraph: list[str] = []
    code: list[str] = []
    in_code = False

    def flush_paragraph() -> None:
        if paragraph:
            joined = " ".join(part.strip() for part in paragraph if part.strip())
            if joined:
                blocks.append(Block(kind=BlockKind.PARAGRAPH, text=joined))
            paragraph.clear()

    i = 0
    while i < len(lines):
        line = lines[i]
        fence = _FENCE.match(line)
        if in_code:
            if fence:
                blocks.append(Block(kind=BlockKind.CODE, text="\n".join(code)))
                code.clear()
                in_code = False
            else:
                code.append(line)
            i += 1
            continue
        if fence:
            flush_paragraph()
            in_code = True
            i += 1
            continue
        if not line.strip():
            flush_paragraph()
            i += 1
            continue
        heading = _HEADING.match(line)
        if heading:
            flush_paragraph()
            blocks.append(
                Block(kind=BlockKind.HEADING, text=heading.group(2).strip(), level=len(heading.group(1)))
            )
            i += 1
            continue
        # pipe table: a row line followed by a separator line
        if line.strip().startswith("|") and i + 1 < len(lines) and _TABLE_SEP.match(lines[i + 1]):
            flush_paragraph()
            rows = [_split_row(line)]
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(_split_row(lines[i]))
                i += 1
            blocks.append(Block(kind=BlockKind.TABLE, rows=rows))
            continue
        bullet = _BULLET.match(line)
        if bullet:
            flush_paragraph()
            blocks.append(Block(kind=BlockKind.BULLET, text=bullet.group(1).strip()))
            i += 1
            continue
        number = _NUMBER.match(line)
        if number:
            flush_paragraph()
            blocks.append(Block(kind=BlockKind.NUMBER, text=number.group(1).strip()))
            i += 1
            continue
        quote = _QUOTE.match(line)
        if quote:
            flush_paragraph()
            blocks.append(Block(kind=BlockKind.QUOTE, text=quote.group(1).strip()))
            i += 1
            continue
        paragraph.append(line)
        i += 1

    flush_paragraph()
    if in_code and code:  # unterminated fence: keep what we have
        blocks.append(Block(kind=BlockKind.CODE, text="\n".join(code)))
    return blocks


def blocks_to_markdown(title: str, blocks: list[Block]) -> str:
    """Render structured blocks back to Markdown text."""
    out: list[str] = []
    if title:
        out.append(f"# {title}")
        out.append("")
    for block in blocks:
        if block.kind is BlockKind.HEADING:
            level = max(1, min(6, block.level or 1))
            out.append(f"{'#' * level} {block.text}")
        elif block.kind is BlockKind.BULLET:
            out.append(f"- {block.text}")
        elif block.kind is BlockKind.NUMBER:
            out.append(f"1. {block.text}")
        elif block.kind is BlockKind.QUOTE:
            out.append(f"> {block.text}")
        elif block.kind is BlockKind.CODE:
            out.append("```")
            out.append(block.text)
            out.append("```")
        elif block.kind is BlockKind.TABLE:
            if block.rows:
                out.append("| " + " | ".join(block.rows[0]) + " |")
                out.append("| " + " | ".join("---" for _ in block.rows[0]) + " |")
                for row in block.rows[1:]:
                    out.append("| " + " | ".join(row) + " |")
        else:
            out.append(block.text)
        out.append("")
    return "\n".join(out).strip() + "\n"


def blocks_to_html(title: str, blocks: list[Block]) -> str:
    """Render structured blocks to a minimal, escaped HTML fragment."""
    parts: list[str] = []
    if title:
        parts.append(f"<h1>{html.escape(title)}</h1>")
    for block in blocks:
        text = html.escape(block.text)
        if block.kind is BlockKind.HEADING:
            level = max(1, min(6, block.level or 1))
            parts.append(f"<h{level}>{text}</h{level}>")
        elif block.kind is BlockKind.BULLET:
            parts.append(f"<li>{text}</li>")
        elif block.kind is BlockKind.NUMBER:
            parts.append(f"<li>{text}</li>")
        elif block.kind is BlockKind.QUOTE:
            parts.append(f"<blockquote>{text}</blockquote>")
        elif block.kind is BlockKind.CODE:
            parts.append(f"<pre><code>{text}</code></pre>")
        elif block.kind is BlockKind.TABLE:
            rows = "".join(
                "<tr>" + "".join(f"<td>{html.escape(c)}</td>" for c in row) + "</tr>"
                for row in block.rows
            )
            parts.append(f"<table>{rows}</table>")
        else:
            parts.append(f"<p>{text}</p>")
    body = "\n".join(parts)
    heading = html.escape(title) if title else "Document"
    return (
        "<!doctype html>\n<html><head><meta charset=\"utf-8\">"
        f"<title>{heading}</title></head><body>\n{body}\n</body></html>\n"
    )


def markdown_to_text(text: str) -> str:
    """Flatten Markdown to plain text for previews and summaries."""
    blocks = parse_markdown(text)
    lines: list[str] = []
    for block in blocks:
        if block.kind is BlockKind.TABLE:
            for row in block.rows:
                lines.append("  ".join(row))
        elif block.kind is BlockKind.HEADING:
            lines.append(block.text.upper())
        else:
            lines.append(block.text)
    return "\n".join(line for line in lines if line is not None).strip()
