---
name: research
description: Research a topic by inspecting the documents in the Nexus workspace and summarising the findings.
version: 1.0.0
author: Nexus
tags: [research, search, summarise, documents]
requires_tools: [list_files, read_file]
# Only these tools may be called while this skill is active.
permissions:
  tools: [list_files, read_file]
  filesystem: read
  network: false
examples:
  - "Research the notes in projects/ and summarise the key points"
  - "Find and read every markdown document and list the open questions"
---

# Research

Use this skill when the user asks you to research, investigate, summarise or
gather information from material that already exists in the workspace.

## Steps

1. Use `list_files` to explore the workspace and locate relevant documents
   (start at the root, then narrow into `projects/`, `docs/` or the folder the
   user named).
2. Use `read_file` to read the most promising files. Read several before
   drawing conclusions; do not stop at the first match.
3. Extract the facts that answer the user's question, keeping track of the
   source file for each fact.
4. Produce a concise summary: the answer first, then supporting points, then
   any open questions or gaps you could not resolve.

## Rules

- Never invent sources or quotes — only report what you actually read.
- If nothing relevant is found, say so explicitly and suggest what to look for.
- Prefer primary material over assumptions.
