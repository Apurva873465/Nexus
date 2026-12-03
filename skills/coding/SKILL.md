---
name: coding
description: Write, review and explain code for a project in the workspace, following the existing conventions.
version: 1.0.0
author: Nexus
tags: [code, programming, debug, refactor, review]
requires_tools: [list_files, read_file]
permissions:
  tools: [list_files, read_file]
  filesystem: read
  network: false
examples:
  - "Review the Python files in projects/demo and list the bugs"
  - "Explain what core/planner/planner.py does"
---

# Coding

Use this skill for programming tasks: writing code, explaining code, reviewing
it for correctness, or planning a refactor.

## Steps

1. `list_files` to map the relevant part of the project.
2. `read_file` the files you intend to change or discuss — never guess at their
   contents.
3. Work out the smallest correct change or answer. Match the surrounding code
   style; do not introduce new dependencies without a clear reason.
4. Explain your answer plainly: what the code does, what you would change and
   why.

## Rules

- Show real code that matches the project, not pseudo-code.
- Call out uncertainty and assumptions explicitly.
- Prefer simple, readable solutions over clever ones.
