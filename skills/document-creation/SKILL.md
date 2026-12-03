---
name: document-creation
description: Create, read, convert and summarise professional documents with the Phase 9 document studio — Markdown-driven reports, letters, invoices, resumes and memos as PDF/DOCX/TXT/Markdown, plus spreadsheets (XLSX/CSV), using built-in templates and verifying every output.
version: 1.0.0
author: Nexus
tags: [document, docx, pdf, markdown, report, invoice, resume, template, spreadsheet, xlsx, csv, summarise, convert]
requires_tools:
  [
    list_files,
    document_status,
    list_document_templates,
    inspect_document,
    read_document,
    summarize_document,
    preview_document,
    create_document,
    create_spreadsheet,
    convert_document,
    export_markdown,
    verify_document,
  ]
# Rendered locally; a missing library disables only the formats that need it.
python_dependencies: [python-docx, openpyxl, reportlab, pypdf]
permissions:
  tools:
    [
      list_files,
      document_status,
      list_document_templates,
      inspect_document,
      read_document,
      summarize_document,
      preview_document,
      create_document,
      create_spreadsheet,
      convert_document,
      export_markdown,
      verify_document,
    ]
  filesystem: workspace
  network: false
examples:
  - "Write a one-page project report and save it as a PDF"
  - "Create an invoice for these line items as a DOCX file"
  - "Turn this meeting transcript into a Markdown summary document"
  - "Make a monthly budget spreadsheet from these numbers"
  - "Convert outputs/documents/report.md into a PDF"
---

# Document Creation

Use this skill for any task that produces, reads or converts a rich document
or spreadsheet. All work runs through the Phase 9 document studio, which is
local (python-docx, openpyxl, ReportLab, pypdf) and writes professional files.
The content is authored in a small Markdown subset — headings (`#`/`##`),
paragraphs, bullet lists (`-`), numbered lists (`1.`), fenced code, quotes and
GitHub-style pipe tables — and rendered into the requested format.

## Steps

1. `document_status` to confirm which formats and libraries are available and
   where outputs are written (`outputs/documents/`).
2. `list_document_templates` to see the built-in scaffolds (`report`, `letter`,
   `invoice`, `resume`, `memo`, `meeting-notes`, and the spreadsheets `budget`,
   `inventory`, `timesheet`, `task-tracker`).
3. Choose the output format: rich documents as `docx`, `pdf`, `txt` or `md`;
   spreadsheets as `xlsx` or `csv`.
4. Create the file with `create_document` (pass `title`, an optional
   `subtitle`/`author`, Markdown `content` and/or a `template`) or
   `create_spreadsheet` (pass `sheets`, or `columns` + `rows`, or a `template`).
   Every create verifies the file before reporting success.
5. To work from an existing file: `read_document` to extract its text and
   structure, `inspect_document` for metadata, `summarize_document` for an
   offline extractive summary and `preview_document` for a text/HTML preview.
6. To change format within a family: `convert_document`
   (`pdf`/`docx`/`txt`/`md`, or `xlsx`/`csv`). Cross-family conversions are not
   supported and are reported as such.
7. To hand Markdown to another tool: `export_markdown`.
8. Confirm the produced file with `verify_document` (or `inspect_document`) and
   report its path, format, size and page/word counts.

## Rules

- Write outputs under `outputs/documents/` (presentations use
  `outputs/presentations/`) and never overwrite a source file.
- Only claim a document was created when the tool returned success and the file
  exists at the returned path — creation tools run `verify_document` internally.
- Keep spreadsheet numbers numeric (no quotes around values) and write formulas
  with a leading `=` so the sheet can compute.
- Templates are starting points: fill the bracketed placeholders (`[date]`,
  `[name]`, …) with the user's real content before saving.
- Reading, inspecting, summarising and verifying are read-only; creation,
  conversion and export require approval when the permission mode asks.
- Keep paths workspace-relative; a path that escapes the workspace is rejected.
