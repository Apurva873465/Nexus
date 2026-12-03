"""Named document templates (Phase 9).

Templates are data — a starting structure the agent can fill in — so a request
like "make me an invoice" produces a sensible scaffold instead of a blank page.
Three families are provided: rich documents, spreadsheets and presentations.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from .errors import UnsupportedDocumentError
from .schemas import (
    Block,
    BlockKind,
    DocumentContent,
    DocumentKind,
    PresentationContent,
    SheetData,
    SlideData,
    SpreadsheetContent,
)


class DocumentTemplate(BaseModel):
    """A named scaffold for one of the three document families."""

    name: str
    kind: DocumentKind
    description: str
    # rich documents
    title: str = ""
    sections: list[Block] = Field(default_factory=list)
    # spreadsheets
    columns: list[str] = Field(default_factory=list)
    sample_rows: list[list[str]] = Field(default_factory=list)
    # presentations
    slide_titles: list[str] = Field(default_factory=list)


def _h(text: str, level: int = 1) -> Block:
    return Block(kind=BlockKind.HEADING, text=text, level=level)


def _p(text: str) -> Block:
    return Block(kind=BlockKind.PARAGRAPH, text=text)


def _b(text: str) -> Block:
    return Block(kind=BlockKind.BULLET, text=text)


_TEMPLATES: dict[str, DocumentTemplate] = {
    "report": DocumentTemplate(
        name="report",
        kind=DocumentKind.DOCUMENT,
        description="A general document/report with summary, body and conclusion sections.",
        title="Report",
        sections=[
            _h("Summary"),
            _p("Summarise the key findings here."),
            _h("Background"),
            _p("Provide the relevant context."),
            _h("Findings"),
            _b("Finding one."),
            _b("Finding two."),
            _h("Conclusion"),
            _p("State the conclusion and any recommendations."),
        ],
    ),
    "letter": DocumentTemplate(
        name="letter",
        kind=DocumentKind.DOCUMENT,
        description="A formal letter with a salutation, body and sign-off.",
        title="Letter",
        sections=[
            _p("Dear [Recipient],"),
            _p("Write the body of the letter here."),
            _p("Yours sincerely,"),
            _p("[Your name]"),
        ],
    ),
    "invoice": DocumentTemplate(
        name="invoice",
        kind=DocumentKind.DOCUMENT,
        description="An invoice with a line-item table and a total.",
        title="Invoice",
        sections=[
            _p("Invoice number: [INV-0001]"),
            _p("Date: [date]"),
            _h("Bill to", 2),
            _p("[Customer name]"),
            Block(
                kind=BlockKind.TABLE,
                rows=[
                    ["Description", "Qty", "Unit price", "Amount"],
                    ["[Item]", "1", "0.00", "0.00"],
                ],
            ),
            _p("Total: [amount]"),
        ],
    ),
    "resume": DocumentTemplate(
        name="resume",
        kind=DocumentKind.DOCUMENT,
        description="A single-page resume with experience, education and skills.",
        title="Resume",
        sections=[
            _h("Profile"),
            _p("A short professional summary."),
            _h("Experience"),
            _b("[Role] — [Company] ([dates])"),
            _b("Achievement or responsibility."),
            _h("Education"),
            _b("[Degree] — [Institution] ([dates])"),
            _h("Skills"),
            _b("[Skill one]"),
            _b("[Skill two]"),
        ],
    ),
    "memo": DocumentTemplate(
        name="memo",
        kind=DocumentKind.DOCUMENT,
        description="An internal memo (To/From/Subject then the message).",
        title="Memo",
        sections=[
            _p("To: [recipient]"),
            _p("From: [author]"),
            _p("Subject: [subject]"),
            _h("Message"),
            _p("Write the memo here."),
        ],
    ),
    "meeting-notes": DocumentTemplate(
        name="meeting-notes",
        kind=DocumentKind.DOCUMENT,
        description="Meeting notes with attendees, agenda, decisions and actions.",
        title="Meeting notes",
        sections=[
            _p("Date: [date]"),
            _h("Attendees", 2),
            _b("[Name]"),
            _h("Agenda", 2),
            _b("[Topic]"),
            _h("Decisions", 2),
            _b("[Decision]"),
            _h("Action items", 2),
            _b("[Owner] — [action] — [due date]"),
        ],
    ),
    "budget": DocumentTemplate(
        name="budget",
        kind=DocumentKind.SPREADSHEET,
        description="A monthly budget with income and expense columns.",
        columns=["Category", "Budget", "Actual", "Difference"],
        sample_rows=[
            ["Income", "0.00", "0.00", "=B2-C2"],
            ["Rent", "0.00", "0.00", "=B3-C3"],
            ["Utilities", "0.00", "0.00", "=B4-C4"],
        ],
    ),
    "inventory": DocumentTemplate(
        name="inventory",
        kind=DocumentKind.SPREADSHEET,
        description="An inventory list with SKU, quantity and price columns.",
        columns=["SKU", "Item", "Quantity", "Unit price", "Value"],
        sample_rows=[["[SKU-001]", "[item]", "0", "0.00", "=C2*D2"]],
    ),
    "timesheet": DocumentTemplate(
        name="timesheet",
        kind=DocumentKind.SPREADSHEET,
        description="A timesheet with day, hours and task columns.",
        columns=["Date", "Task", "Hours", "Notes"],
        sample_rows=[["[date]", "[task]", "0", ""]],
    ),
    "task-tracker": DocumentTemplate(
        name="task-tracker",
        kind=DocumentKind.SPREADSHEET,
        description="A simple task tracker with owner, status and due date.",
        columns=["Task", "Owner", "Status", "Due"],
        sample_rows=[["[task]", "[owner]", "Todo", "[date]"]],
    ),
    "pitch-deck": DocumentTemplate(
        name="pitch-deck",
        kind=DocumentKind.PRESENTATION,
        description="A startup pitch deck skeleton (problem → team → ask).",
        slide_titles=[
            "Problem",
            "Solution",
            "Market",
            "Product",
            "Business model",
            "Traction",
            "Team",
            "The ask",
        ],
    ),
    "project-update": DocumentTemplate(
        name="project-update",
        kind=DocumentKind.PRESENTATION,
        description="A project status update deck (progress, risks, next steps).",
        slide_titles=["Overview", "Progress", "Risks", "Next steps"],
    ),
    "lesson-plan": DocumentTemplate(
        name="lesson-plan",
        kind=DocumentKind.PRESENTATION,
        description="A lesson-plan deck (objectives, activities, assessment).",
        slide_titles=["Objectives", "Materials", "Activities", "Assessment", "Homework"],
    ),
}


def template_names() -> list[str]:
    return sorted(_TEMPLATES)


def list_templates(*, kind: DocumentKind | None = None) -> list[DocumentTemplate]:
    templates = [_TEMPLATES[name] for name in template_names()]
    if kind is not None:
        templates = [t for t in templates if t.kind is kind]
    return templates


def get_template(name: str) -> DocumentTemplate:
    key = str(name).strip().lower()
    if key not in _TEMPLATES:
        allowed = ", ".join(template_names())
        raise UnsupportedDocumentError(f"Unknown template '{name}'. Available: {allowed}")
    return _TEMPLATES[key]


def document_from_template(
    template: DocumentTemplate,
    *,
    title: str = "",
    extra_blocks: list[Block] | None = None,
    replace_sections: bool = False,
) -> DocumentContent:
    """Build a :class:`DocumentContent` from a document template."""
    blocks = [] if replace_sections else [b.model_copy(deep=True) for b in template.sections]
    if extra_blocks:
        blocks.extend(extra_blocks)
    return DocumentContent(title=title or template.title, blocks=blocks)


def spreadsheet_from_template(
    template: DocumentTemplate,
    *,
    title: str = "",
    rows: list[list[object]] | None = None,
) -> SpreadsheetContent:
    """Build a :class:`SpreadsheetContent` from a spreadsheet template."""
    body: list[list[object]] = []
    if template.columns:
        body.append(list(template.columns))
    if rows:
        body.extend([list(row) for row in rows])
    elif template.sample_rows:
        body.extend([list(row) for row in template.sample_rows])
    sheet = SheetData(name=template.name[:31] or "Sheet1", rows=body)
    return SpreadsheetContent(title=title or template.title or template.name, sheets=[sheet])


def presentation_from_template(
    template: DocumentTemplate,
    *,
    title: str = "",
    subtitle: str = "",
    slides: list[SlideData] | None = None,
) -> PresentationContent:
    """Build a :class:`PresentationContent` from a presentation template."""
    built = slides or [SlideData(title=t) for t in template.slide_titles]
    return PresentationContent(title=title or template.title or template.name, subtitle=subtitle, slides=built)
