---
name: text-tools
description: Analyse and transform short pieces of text - word counts, statistics and URL slugs.
version: 1.0.0
author: Nexus
tags: [text, words, count, slug, analyse]
requires_tools: []
# This skill PROVIDES its own tools via tools.py.
provides_tools: [count_words, slugify_text]
permissions:
  tools: [count_words, slugify_text]
  filesystem: none
  network: false
examples:
  - "How many words are in this paragraph?"
  - "Turn 'Hello World Again' into a URL slug"
---

# Text Tools

Use this skill for small, self-contained text operations.

## Steps

1. Use `count_words` to report word, character and line counts for a block of
   text.
2. Use `slugify_text` to convert a title into a clean URL slug.
3. Report the tool's result directly and concisely.

## Rules

- These tools operate on the text you pass; they do not read files.
- Do not modify the user's text unless the request is explicitly a transform.
