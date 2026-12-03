---
name: presentation-creation
description: Build PowerPoint decks with the Phase 9 document studio — a cover slide plus content slides (bullets and speaker notes) from an outline or a built-in template such as pitch-deck, project-update or lesson-plan, then verify the produced .pptx.
version: 1.0.0
author: Nexus
tags: [presentation, pptx, powerpoint, slides, deck, pitch, template, outline]
requires_tools:
  [
    list_files,
    document_status,
    list_document_templates,
    inspect_document,
    read_document,
    create_presentation,
    verify_document,
  ]
# Rendered locally with python-pptx; no network or external service required.
python_dependencies: [python-pptx]
permissions:
  tools:
    [
      list_files,
      document_status,
      list_document_templates,
      inspect_document,
      read_document,
      create_presentation,
      verify_document,
    ]
  filesystem: workspace
  network: false
examples:
  - "Create a five-slide pitch deck for my coffee subscription startup"
  - "Turn this outline into a project update deck with speaker notes"
  - "Make a lesson-plan presentation on the water cycle for a year-5 class"
  - "Build a deck from the pitch-deck template and fill in each slide"
  - "Check how many slides are in outputs/presentations/deck.pptx"
---

# Presentation Creation

Use this skill for any task that produces a PowerPoint deck. All work runs
through the Phase 9 document studio (python-pptx) and writes a real `.pptx`
under `outputs/presentations/`. Each deck starts with a cover slide (title and
optional subtitle) followed by one content slide per item, and every produced
file is verified before the tool reports success.

## Steps

1. `document_status` to confirm the studio is available and see the template
   list; `list_document_templates` with kind `presentation` for the deck
   scaffolds (`pitch-deck`, `project-update`, `lesson-plan`).
2. Decide the deck shape. Either:
   - pass an explicit `slides` array — each item is
     `{title, subtitle, bullets, notes}` — or
   - name a `template` to start from its `slide_titles` and then layer your
     content on top.
3. Call `create_presentation` with the `title` (cover slide), an optional
   `subtitle`/`author`, and the `slides` and/or `template`. Name the `output`
   path, or let the tool place it under `outputs/presentations/`.
4. Keep bullet text short and parallel; put the longer explanation in `notes`
   so it becomes the speaker notes rather than cluttering the slide.
5. Confirm the deck with `verify_document` (or `inspect_document`) and report
   its path, slide count and size.

## Rules

- Write decks under `outputs/presentations/` and never overwrite a source file.
- Only claim a deck was created when the tool returned success and the file
  exists at the returned path — creation runs `verify_document` internally.
- Templates are starting points: replace the placeholder slide titles/bullets
  with the user's real content before saving.
- A deck always has a cover slide; do not repeat the title as a content slide.
- Creation requires approval when the permission mode asks; reading and
  inspecting a deck are read-only.
- Keep paths workspace-relative; a path that escapes the workspace is rejected.
