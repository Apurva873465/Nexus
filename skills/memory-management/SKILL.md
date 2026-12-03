---
name: memory-management
description: Remember and recall persistent project context with the Phase 10 memory studio — store projects, user preferences, task history, skill usage, technical config, conversation and free-form notes, then retrieve the most relevant memory or assemble a full project context to resume work without repeating yourself.
version: 1.0.0
author: Nexus
tags: [memory, context, project, preference, recall, task-history, skill-usage, config, conversation, resume, persistence]
requires_tools:
  [
    memory_status,
    list_projects,
    get_project,
    recall_memory,
    build_project_context,
    list_preferences,
    list_tasks,
    list_skill_usage,
    list_config,
    get_conversation,
    remember,
    update_memory,
    forget_memory,
    upsert_project,
    delete_project,
    set_preference,
    set_config,
    record_task,
    record_skill_usage,
    record_conversation_turn,
  ]
# Backed by a local SQLite file; no extra libraries beyond the core stack.
python_dependencies: []
permissions:
  tools:
    [
      memory_status,
      list_projects,
      get_project,
      recall_memory,
      build_project_context,
      list_preferences,
      list_tasks,
      list_skill_usage,
      list_config,
      get_conversation,
      remember,
      update_memory,
      forget_memory,
      upsert_project,
      delete_project,
      set_preference,
      set_config,
      record_task,
      record_skill_usage,
      record_conversation_turn,
    ]
  filesystem: workspace
  network: false
examples:
  - "Remember that this project keeps all caches on the D drive"
  - "What do you know about the Nexus project?"
  - "Resume the website-redesign project using everything stored about it"
  - "My preferred report format is Markdown — save that as a preference"
  - "What tasks have we done on this project, and which skills did we use?"
---

# Memory Management

Use this skill whenever a request is about **remembering, reviewing or resuming
context** rather than performing a one-off action. The Phase 10 memory studio
persists six categories of knowledge in a local SQLite database
(`database/memory.sqlite3`) — projects, user preferences, task history, skill
usage, technical configuration and conversation — plus free-form notes, and
retrieves the most relevant of them for a query.

## Steps

1. `memory_status` to confirm the store is available and see how much is stored
   in each category.
2. To start or update a project: `upsert_project` (name, title, description,
   status, root path, tags).
3. To record context: `remember` (a fact/note/decision, with an optional project,
   kind and tags) and `record_task` (task history with a status).
4. To record how the user wants things done: `set_preference` (approved
   preferences) and `set_config` (technical values worth keeping across runs).
5. To log capability use: `record_skill_usage`, and to store chat history:
   `record_conversation_turn`.
6. To retrieve: `recall_memory` (relevant matches for a query, `keyword` or
   `vector` scoring) or `build_project_context` — which assembles the project's
   metadata, most relevant memories, recent tasks, approved preferences, config
   and recent conversation into one bundle. This is how a project is resumed
   without the user repeating themselves.
7. To review and clean up: `list_projects`, `get_project`, `list_preferences`,
   `list_tasks`, `list_skill_usage`, `list_config` and `get_conversation`;
   then `update_memory`, `forget_memory` or `delete_project` to correct or
   remove what is no longer wanted.

## Rules

- Only store what is durable and useful: preferences the user approved, stable
  technical facts, project decisions, task outcomes and skill usage. Do not
  store secrets, credentials or one-off chatter.
- Preferences are recorded as `approved` only when the user has actually stated
  them; treat unapproved preferences as suggestions.
- When resuming work, call `build_project_context` (with the current focus as
  the `query`) **before** asking the user to re-explain anything.
- Reads (`recall_memory`, listing and context building) are SAFE; every write,
  update or delete is MODERATE and may require approval.
- Keep project names stable and short — the name is the project's identity, so
  `upsert_project` updates an existing project rather than creating a duplicate.
