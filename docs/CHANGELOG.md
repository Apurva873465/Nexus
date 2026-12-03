# Changelog

All notable changes to Nexus are recorded in this file.
Format loosely follows Keep a Changelog; versioning begins at the first
releasable build (Phases 0-5 = first usable version).

## [Unreleased]

### Fixed - Frontend polish (2026-12-03)
- `ProvidersScreen.tsx`: the "Task → provider defaults" table rendered the routing object (`{provider, model}`) directly and crashed React ("Objects are not valid as a React child"). The table now shows separate **Provider** and **Model** columns.
- `ProvidersScreen.tsx`: model discovery is skipped for disabled/unconfigured providers, so the UI no longer triggers `502` responses (and the associated console/back-end log noise) from `/providers/models`.
- `ProvidersScreen.tsx`: the model `Select` now always shows the provider's current default model and is disabled when the provider is disabled.
- `main.tsx`: opted in to the React Router v7 future flags (`v7_startTransition`, `v7_relativeSplatPath`) to silence the console warnings emitted on every route.
- `ApprovalContext.tsx`: the global approval poller now pauses while the window is hidden, cutting idle back-end log chatter.
- `types.ts` / `api.ts`: corrected the `/providers/tasks` response type (`Record<string, TaskRoute>`, new `TaskRoute` interface).

### Added - Phase 13: Advanced Autonomous Agent (2026-12-02)
- `core/autonomy/` — the advanced autonomous-agent subsystem:
  - `bus.py`: a thread-safe, bounded (`history_limit=500`) `MessageBus` for agent-to-agent communication (publish/messages/latest/transcript/clear).
  - `schemas.py`: `AgentRole`, `Delegation`, `SpecialistResult`, `CoordinationResult`, `AgentMessage`, `JobStatus`, `JobRecord`, `WorkflowStep`, `WorkflowDefinition`, `WorkflowRun`, `ScheduleEntry`, `Diagnosis`, `RepairAttempt`, `RepairReport`, `PluginInfo`, `MarketplaceEntry`, `RemoteStatus`.
  - `specialists.py`: `SpecialistRegistry` seeded with five roles (`general`, `research`, `coding`, `media`, `quality`).
  - `coordinator.py`: `AgentCoordinator` (role-detection + clause-split planning, message-bus sharing, quality check) and `AgentDispatcher` (one specialised `Agent` per role over the base brain).
  - `workflows.py`: `WorkflowLibrary` with the built-ins `research-report`, `code-and-test`, `media-pipeline` and `full-package`, plus a dependency-aware `WorkflowRunner`.
  - `jobs.py`: `JobManager` (submit/cancel/delete/wait/active/shutdown) with an atomic-JSON `JobStore`.
  - `scheduler.py`: `WorkflowScheduler` (interval tick → background jobs) with a persisted `ScheduleStore`.
  - `diagnostics.py`: pattern-driven `Diagnoser` (import/dependency/syntax/network/permission/timeout/disk/… categories with evidence + confidence) and a bounded `RepairCycle`.
  - `marketplace.py`: `SkillMarketplace` (catalog/search/install/remove + installed marking) over a local catalog.
  - `plugins.py`: `PluginLoader` (discover + load) that only loads code when `allow_code` is set.
  - `remote.py`: `RemoteAccess` gate (off by default, loopback-only unless overridden, token-checked).
  - `studio.py`: `AutonomyStudio` facade wiring everything into one application-owned object.
- `core/tools/autonomy.py`: **24 autonomy tools** (`AUTONOMY_TOOLS`) — 12 SAFE, 9 MODERATE, 3 HIGH — routed through the Phase 5 `ToolRunner` (permissions/approvals/audit).
- Backend route `app/backend/nexus_backend/routers/autonomy.py`: **26 routes** under `/api/autonomy` — `GET /status`, `/specialists`, `POST /plan`, `POST /coordinate`, `GET /workflows`, `/workflows/{id}`, `POST /workflows/{id}/run`, `GET /jobs`, `/jobs/{id}`, `POST /jobs/coordination`, `/jobs/workflow`, `/jobs/{id}/cancel`, `DELETE /jobs/{id}`, `GET /schedules`, `POST /schedules`, `DELETE /schedules/{id}`, `POST /schedules/{id}/enabled`, `POST /diagnose`, `GET /marketplace`, `/marketplace/installed`, `/marketplace/search`, `POST /marketplace/{id}/install`, `DELETE /marketplace/{id}?confirm=true`, `GET /plugins`, `POST /plugins/load`, `GET /remote` (503 when the subsystem is disabled).
- Frontend: `app/frontend/src/screens/AutonomyScreen.tsx` — an eight-tab screen (Overview, Coordinate, Workflows, Jobs, Schedules, Diagnose, Marketplace, Plugins & Remote); `nexus.autonomy` client helpers in `src/lib/api.ts`; the Phase 13 types in `src/lib/types.ts`; the `/autonomy` route and "Autonomy" sidebar entry.
- Settings: `NEXUS_AUTONOMY_ENABLED` (true), `NEXUS_WORKFLOW_TICK_SECONDS` (5), `NEXUS_AUTONOMY_MAX_DELEGATIONS` (4), `NEXUS_JOBS_PATH`, `NEXUS_SCHEDULES_PATH`, `NEXUS_SKILL_CATALOG_DIR`, `NEXUS_PLUGINS_DIR`, `NEXUS_PLUGINS_ENABLED` (false), `NEXUS_REMOTE_ACCESS_ENABLED` (false), `NEXUS_REMOTE_ACCESS_TOKEN`, `NEXUS_REMOTE_HOST` (127.0.0.1), `NEXUS_REMOTE_PORT` (0).
- Tests: `tests/autonomy/` (core, jobs, diagnostics, marketplace, studio, tools + shared fixtures) and `tests/backend/test_autonomy_api.py` — 80 new tests.

### Changed - Phase 13 (2026-12-02)
- `app/backend/nexus_backend/main.py`: builds the `AutonomyStudio` (shared bus, skills dir, catalog, plugins, job/schedule stores, remote gate), attaches it to `runtime.autonomy` + `app.state.autonomy`, unregisters the autonomy tools when disabled, and starts/stops it in the lifespan.
- `core/execution/runtime.py`: added the optional `autonomy` field to `ToolRuntime`.
- `app/backend/nexus_backend/routers/__init__.py`: mounts the autonomy router.
- `app/frontend/src/App.tsx` + `components/layout/Sidebar.tsx`: added the `/autonomy` route and nav entry.
- `.env.example`: documented the Phase 13 settings.
- `.gitignore`: ignore `database/autonomy_jobs.json`, `database/autonomy_schedules.json` and `plugins/**`.

### Fixed - Phase 13 (2026-12-02)
- `main.py` lifespan logging called `len()` on the integer `schedules` count (`TypeError: object of type 'int' has no len()`); removed the stray `len()`.
- `AgentCoordinator` / `WorkflowRunner` used `self.bus = bus or MessageBus()`; because `MessageBus` defines `__len__`, an empty bus is falsy and the caller's bus was discarded. Now `bus if bus is not None else MessageBus()`.
- `SkillMarketplace._installed_ids()` iterated the non-iterable skill registry (the `TypeError` was swallowed, so installed markers were always empty); now uses `self.loader.discover().ids()`.

### Verified - Phase 13 (2026-12-02)
- Full pytest suite: **760 passed, 1 skipped** (Phase 13 adds 80; no regression).
- Live backend: `/api/autonomy/status` reports 5 specialists, 4 workflows and a running scheduler; `/plan`, `/diagnose`, `/marketplace`, `/plugins`, `/jobs`, `/schedules` and `/remote` respond; a live `/api/autonomy/coordinate` returned a real specialist result via Groq `llama-3.3-70b-versatile`.
- `npm run build` (strict `tsc -b` + `vite build`) -> `dist/` emitted cleanly.

### Added - Phase 12: Testing, Security and Optimization (2026-12-02)
- `core/sqlite.py` — a shared `apply_pragmas()` helper applied to every SQLite connection by both the application database and the memory store: `foreign_keys=ON`, `journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=5000`, a bounded page cache and `temp_store=MEMORY`.
- `core/backup/` — a backup & restore subsystem:
  - `errors.py`: `BackupError` base plus `BackupNotFoundError` and `BackupValidationError`.
  - `manager.py`: `BackupManager` captures the durable state (application DB + memory DB + non-secret `config/`) into a timestamped, checksummed `.nexusbackup.zip` under `<root>/backups`. Databases are snapshotted with SQLite's online backup API; restore verifies every file's SHA-256 before overwriting and writes an automatic `pre-restore` safety archive first; archives are pruned to a retention count.
- `app/backend/nexus_backend/security.py` — `SecurityHeadersMiddleware` attaching `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, a strict `Content-Security-Policy` (`default-src 'none'`), `Cross-Origin-Opener-Policy`, `Permissions-Policy` and `X-Permitted-Cross-Domain-Policies` to every response.
- Backend route `app/backend/nexus_backend/routers/backup.py`: `GET /api/backup/status`, `GET /api/backup`, `POST /api/backup`, `GET /api/backup/{name}`, `POST /api/backup/{name}/restore?confirm=true`, `DELETE /api/backup/{name}?confirm=true` (restore/delete require explicit confirmation; a disabled subsystem returns 503).
- Backup settings `NEXUS_BACKUP_ENABLED` (default true), `NEXUS_BACKUP_DIR`, `NEXUS_BACKUP_MAX_ARCHIVES` (20).
- Tests: `tests/backup/test_backup_manager.py`, `tests/backend/test_backup_api.py` and `tests/backend/test_reliability_api.py` — 27 new tests covering backup lifecycle, confirm guards, traversal confinement, checksum-tamper detection, retention pruning, HTTP security headers, SQLite PRAGMAs, database recovery, restart idempotency, error recovery and secret redaction.

### Changed - Phase 12 (2026-12-02)
- `app/backend/nexus_backend/database.py` + `core/memory/store.py`: connection PRAGMAs now delegate to `core.sqlite.apply_pragmas` (the two files were referencing it without importing it — a latent `NameError` on every connection — now fixed by adding `from core.sqlite import apply_pragmas`).
- `app/backend/nexus_backend/main.py`: registers `SecurityHeadersMiddleware`, builds the `BackupManager` (`app.state.backups`) and logs backup readiness at startup.
- `app/backend/nexus_backend/config_manager.py`: added the three backup settings and a `backup_dir` property.
- `app/backend/nexus_backend/workspace.py`: added `backups/` to the standard directory layout.
- `app/backend/nexus_backend/routers/__init__.py`: mounts the backup router.
- `app/frontend/src-tauri/tauri.conf.json`: replaced `"csp": null` with a restrictive production CSP plus a `devCsp` (Vite HMR websocket + React-refresh inline script).
- `app/frontend/src/lib/api.ts`: `nexus.skills.remove` now sends the backend-required `confirm=true` (skill deletion previously failed with HTTP 428).
- `.gitignore`: ignore `backups/**` and SQLite `-wal`/`-shm` sidecars.

### Verified - Phase 12 (2026-12-02)
- Full pytest suite: **672 passed, 1 skipped** (Phase 12 adds 27; no regression).
- `npm run build` (strict `tsc -b` + `vite build`) -> `dist/` emitted cleanly.
- `cargo check` in `src-tauri` -> clean with the hardened CSP.

### Added - Phase 11: Desktop Interface (2026-12-02)
- `app/frontend/` — the complete Nexus desktop interface (Vite 6 + React 18 + TypeScript 5.6 strict + react-router-dom 6):
  - `src/lib/types.ts`: TypeScript mirrors of every backend schema (health, chat/stream events, providers/models, agent, tools, permissions/approvals/audit, skills, memory, media/images/documents studios, and files).
  - `src/lib/api.ts`: typed HTTP client (`ApiError`, runtime-configurable base via `nexus.apiBase`, `streamSSE` reader) and a `nexus` resource object covering every endpoint, plus `fileUrl()`.
  - `src/styles/theme.css` + `src/styles/global.css`: design tokens (dark default + light theme) and the full component stylesheet.
  - `src/components/ui.tsx`: primitives (`Button`, `Card`, `Field`, `TextInput`, `TextArea`, `Select`, `Switch`, `Badge`, `Chip`, `Stat`, `Spinner`, `EmptyState`, `JsonView`, `Tabs`, `Modal`, `ToastProvider`, `useAsync`).
  - `src/components/layout/Sidebar.tsx` + `AppShell.tsx`: grouped navigation, topbar with backend-online + pending-approval badges and a theme toggle.
  - `src/components/ApprovalDialog.tsx` + `src/state/ApprovalContext.tsx`: global approval modal polling `/api/permissions/approvals`.
  - `src/state/ThemeContext.tsx` (theme persisted to `nexus.theme`); `src/components/ToolRunner.tsx` (reusable JSON tool-invocation panel).
  - 12 screens in `src/screens/`: Chat (SSE streaming + abort), Tasks, Providers, Logs, MediaStudio, ImageStudio, Documents, Gallery, Projects, Skills, Files, Settings.
- `app/frontend/src-tauri/` — Tauri v2 desktop shell: `Cargo.toml`, `build.rs`, `src/main.rs`, `src/lib.rs`, `tauri.conf.json` (product "Nexus", identifier `com.nexus.desktop`, `devUrl` 1420, `frontendDist` ../dist), `capabilities/default.json`, `.cargo/config.toml` (MSRV-aware) and generated `icons/` (+ `icons/generate_icons.py`).
- Backend route `app/backend/nexus_backend/routers/files.py`: read-only workspace browsing for the File Explorer/Gallery — `GET /api/files/list`, `/api/files/read` (text preview), `/api/files/download` (streamed bytes); every path is confined to the workspace via `resolve_within`.
- Tests `tests/backend/test_files_api.py` (7 tests): listing order, escape rejection, not-a-directory, text preview + truncation, 404, and byte download.

### Changed - Phase 11 (2026-12-02)
- `app/backend/nexus_backend/routers/__init__.py`: mounts the new files router.
- `app/backend/nexus_backend/config_manager.py`: widened the `nexus_cors_origins` default to include the Vite dev origins (1420/5173) and the Tauri webview origins (`tauri.localhost`).
- `app/frontend/tsconfig.node.json`: `composite: true` + build-info/out under `node_modules/.tmp` (required by `tsc -b` project references); `@types/node` added.
- `app/frontend/vite.config.ts`: dev port 1420, `/api` proxy to the backend, `@` alias, `es2021` target.
- `app/frontend/src-tauri/Cargo.toml` + `.cargo/config.toml`: MSRV-aware resolution (`resolver = "3"` + `incompatible-rust-versions = "fallback"`) so the shell builds on the machine's rustc 1.89 (selects tauri 2.11.x).

### Verified - Phase 11 (2026-12-02)
- `npm run build` (tsc strict + vite build) -> `dist/` emitted (52 modules; ~239 kB JS / ~14 kB CSS).
- `cargo check` + `cargo build` in `src-tauri` -> the `nexus.exe` desktop binary compiles and links.
- Live smoke test (uvicorn on 127.0.0.1:8765 + Vite dev on 1420): `/api/health`, `/api/health/full`, `/api/files/list`, `/api/providers`, `/api/tools/categories`, `/api/memory/status`, `/api/permissions` all HTTP 200; the Vite proxy serves the app shell and forwards `/api/health` to the backend.
- Full pytest suite: **638 passed, 1 skipped** (no regression) + **7** new files-API tests -> **645 passed, 1 skipped**.

### Added - Phase 10: Memory and Project Intelligence (2026-11-30)
- `core/memory/` package (a self-contained persistent-memory subsystem):
  - `errors.py`: `MemoryError` base plus `MemoryNotFoundError`, `MemoryValidationError`, `MemoryStoreError`.
  - `schemas.py`: `MemoryKind` (conversation/project/preference/task/skill_usage/config/note), `Role`, and the Pydantic models `ConversationTurn`, `ProjectRecord`, `PreferenceRecord`, `TaskRecord`, `SkillUsageRecord`, `ConfigRecord`, `MemoryEntry`, `MemoryHit`, `MemoryQuery`, `ProjectContext`.
  - `store.py`: its own `MemoryBase` `DeclarativeBase` and a `SqliteStore` on a dedicated `database/memory.sqlite3` (WAL + foreign keys), with ORM rows for conversations, projects, preferences, tasks, skill usage, config and free-form entries; `MemoryStore` protocol + row↔model mappers + `counts()`.
  - `retrieval.py`: offline `keyword` (token-overlap query coverage + tag bonus) and `vector` (deterministic `HashingEmbedder` bag-of-words + cosine) scoring, with `select_relevant` and importance/recency tie-breaks that only apply to entries that already match.
  - `engine.py` (`MemoryEngine` facade): remember/recall/update/forget, project/preference/config/task/skill-usage/conversation management, and `build_context()` → rendered `ProjectContext` text.
  - `studio.py` (`MemoryStudio.create/status/close`) — the single facade shared by all tools.
- `core/tools/memory.py`: **20 memory tools** (`MEMORY_TOOLS`) exposed through the Phase 5 `ToolRunner` pipeline — SAFE reads: `memory_status`, `list_projects`, `get_project`, `recall_memory`, `build_project_context`, `list_preferences`, `list_tasks`, `list_skill_usage`, `list_config`, `get_conversation`; MODERATE writes: `remember`, `update_memory`, `forget_memory`, `upsert_project`, `delete_project`, `set_preference`, `set_config`, `record_task`, `record_skill_usage`, `record_conversation_turn`.
- Backend route `app/backend/nexus_backend/routers/memory.py`: `GET /api/memory/status`, `/projects`, `/projects/{name}`, `/preferences`, `/tasks`, `/skills`, `/config`, `/conversation`, `POST /api/memory/recall`, `POST /api/memory/context` (read-only; writes run through `POST /api/tools/{name}/run`).
- Skill `skills/memory-management/SKILL.md` (resume a project via `build_project_context` before re-asking; never store secrets).
- Memory settings `NEXUS_MEMORY_ENABLED` (default true), `NEXUS_MEMORY_DB_PATH`, `NEXUS_MEMORY_MAX_CONTEXT` (8), `NEXUS_MEMORY_DEFAULT_METHOD` (keyword|vector). No new pip dependencies.
- Tests: `tests/memory/*` (`conftest.py`, `test_memory_store`, `test_memory_retrieval`, `test_memory_engine`, `test_memory_tools`) + `tests/backend/test_memory_api.py`; suite total **638 passing, 1 skipped** (Phase 10 adds 36).

### Changed - Phase 10 (2026-11-30)
- `core/tools/__init__.py`: imports/exports `MEMORY_TOOLS`; `build_registry` registers it (**98 tools total**).
- `core/execution/runtime.py`: `ToolRuntime` gained a `memory` field and `shutdown()` now closes the memory studio.
- `app/backend/nexus_backend/main.py`: builds the `MemoryStudio` at startup (when enabled), shares it via the tool runtime, logs `Memory studio ready: ...`, and **unregisters the 20 memory tools** when `NEXUS_MEMORY_ENABLED=false`.
- `app/backend/nexus_backend/config_manager.py`: added the four memory settings + a method validator and a `memory_db_path` property.
- `app/backend/nexus_backend/routers/__init__.py`: mounts the memory router.
- `.env.example`: documented the Phase 10 memory settings.
- `core/memory/retrieval.py`: importance/recency boosts now only adjust memories that already matched (they no longer make an unrelated entry match).
- `core/memory/engine.py` + `core/tools/memory.py`: `upsert_project` now performs a true partial update — fields the caller omits are preserved instead of being reset.

### Verified - Phase 10 (2026-11-30)
- `GET /api/memory/status` -> `enabled=true available=true` on `database/memory.sqlite3`.
- Seeding through `POST /api/tools/{name}/run` (`remember`, `upsert_project`, `set_preference`, `record_task`, `set_config`, `record_conversation_turn`) moved the counts to conversations=1, projects=1, preferences=1, tasks=1, config=1, entries=1.
- `GET /api/memory/projects|preferences|tasks|config|conversation` all return the seeded rows; `POST /api/memory/recall` scores the cache note 1.224999; `POST /api/memory/context` renders project, memory, tasks, preferences and configuration; a missing project returns 404.
- `GET /api/tools?category=memory` -> `count=20`. Full suite **638 passed, 1 skipped**.

### Added - Phase 9: Document and Productivity Studio (2026-11-30)
- `core/documents/` package (a local document-generation and productivity engine):
  - `schemas.py`: `DocumentFormat` (pdf/docx/xlsx/pptx/csv/txt/md), `DocumentKind` (document/spreadsheet/presentation), `Block`/`BlockKind`, `DocumentContent`, `SheetData`/`SpreadsheetContent`, `SlideData`/`PresentationContent`, and the `DocumentInfo`/`DocumentExtract`/`ConversionResult`/`VerificationResult`/`SummaryResult` metadata models.
  - `formats.py`: extension→format mapping, format→kind grouping and per-format library availability reporting.
  - `markdown.py`: a small Markdown subset parser → `Block`s (headings, paragraphs, bullets, numbered, fenced code, quotes, pipe tables) plus `blocks_to_markdown` / `blocks_to_html` / `markdown_to_text`.
  - `readers.py`: `inspect_document` / `read_document` for all 7 formats (python-docx, pypdf, openpyxl, python-pptx, stdlib csv/text).
  - `writers.py`: `write_docx` (python-docx), `write_pdf` (ReportLab Platypus), `write_text` (txt/md), `write_xlsx` (openpyxl), `write_csv` (stdlib), `write_pptx` (python-pptx).
  - `templates.py`: 13 named scaffolds — documents (`report`, `letter`, `invoice`, `resume`, `memo`, `meeting-notes`), spreadsheets (`budget`, `inventory`, `timesheet`, `task-tracker`), presentations (`pitch-deck`, `project-update`, `lesson-plan`).
  - `summarize.py`: offline extractive summariser; `convert.py`: same-family conversion (pdf/docx/txt/md, xlsx/csv); `preview.py`: text + optional HTML preview; `verify.py`: `verify_document` / `ensure_verified`.
  - `engine.py` (`DocumentEngine` façade) and `studio.py` (`DocumentStudio.create` — the single façade shared by all tools).
- `core/tools/documents.py`: **12 document tools** (`DOCUMENT_TOOLS`) exposed through the Phase 5 `ToolRunner` pipeline — SAFE: `document_status`, `list_document_templates`, `inspect_document`, `read_document`, `summarize_document`, `verify_document`; MODERATE: `preview_document`, `create_document`, `create_spreadsheet`, `create_presentation`, `convert_document`, `export_markdown`. Every create/convert/export verifies its output before reporting success.
- Backend route `app/backend/nexus_backend/routers/documents.py`: `GET /api/documents/status`, `/templates`, `POST /api/documents/inspect` (read-only; creation/conversion run through `POST /api/tools/{name}/run`).
- Skills `skills/document-creation/SKILL.md` and `skills/presentation-creation/SKILL.md`.
- Document setting `NEXUS_DOCUMENT_ENABLED` (default true); runtime dependencies `python-docx>=1.1`, `openpyxl>=3.1`, `python-pptx>=0.6.23`, `reportlab>=4.0`, `pypdf>=4.2`.
- Tests: `tests/documents/*` (`conftest.py`, `test_document_engine`, `test_document_tools`, `test_document_formats`) + `tests/backend/test_documents_api.py`; suite total **602 passing, 1 skipped** (Phase 9 adds 69).

### Changed - Phase 9 (2026-11-30)
- `core/tools/__init__.py`: imports/exports `DOCUMENT_TOOLS`; `build_registry` registers it (**78 tools total**).
- `core/execution/runtime.py`: `ToolRuntime` gained a `documents` field and `shutdown()` now closes the document studio.
- `app/backend/nexus_backend/main.py`: builds the `DocumentStudio` at startup (when enabled), shares it via the tool runtime, logs `Document studio ready: ...`, and **unregisters the 12 document tools** when `NEXUS_DOCUMENT_ENABLED=false`.
- `app/backend/nexus_backend/config_manager.py`: added `nexus_document_enabled`.
- `app/backend/nexus_backend/routers/__init__.py`: mounts the documents router.
- `app/backend/nexus_backend/workspace.py`: `outputs/documents` and `outputs/presentations` were already declared output kinds (unchanged).
- `app/backend/requirements.txt` and `.env.example`: document libraries and `NEXUS_DOCUMENT_ENABLED`.

### Verified - Phase 9 (2026-11-30)
- `GET /api/documents/status` -> `enabled=true available=true`, formats `pdf/docx/xlsx/pptx/csv/txt/md`, 13 templates, libraries reported available.
- `GET /api/documents/templates` -> `count=13`; `?kind=spreadsheet` filters; an unknown kind returns 400.
- `POST /api/documents/inspect` round-trips a Markdown file; an escaping path returns 400 and a missing file returns 404.
- `POST /api/tools/create_document/run` writes and verifies a DOCX through the controlled pipeline. Full suite **602 passed, 1 skipped**.

### Added - Phase 8: Browser and Desktop Automation (2026-11-30)
- `core/automation/` package (a safety-first browser & desktop automation layer):
  - `actions.py`: the canonical action vocabulary — `BROWSER_ACTIONS` (26), `DESKTOP_ACTIONS` (16), `FORBIDDEN_ACTIONS` (7: `solve_captcha`, `bypass_captcha`, `bypass_auth`, `steal_credentials`, `export_cookies`, `read_passwords`, `inject_credentials`) and the human-readable sensitive-action labels.
  - `schemas.py`: `ActionRisk`, `ActionOutcome`, `ActionRecord`, `AutomationKind`.
  - `safety.py`: `classify_browser` / `classify_desktop` (risk + reason + sensitive label, incl. payment/auth-flow URL detection), `redact_params` (recursive), `ensure_action_allowed`.
  - `log.py`: `AutomationLog` — a bounded, redacted in-memory audit ring buffer.
  - `facade.py`: `AutomationFacade.perform` — classify → refuse forbidden → dispatch to the worker → record.
  - `browser.py` / `desktop.py`: worker facades; `studio.py`: `AutomationStudio.create/status/history/close`.
- `core/tools/automation.py`: **8 automation tools** (`AUTOMATION_TOOLS`) exposed through the Phase 5 `ToolRunner` pipeline — `automation_status` (SAFE), `browser_session` / `browser_navigate` / `browser_interact` (HIGH), `browser_read` (SAFE), `browser_capture` (MODERATE), `desktop_control` (HIGH), `desktop_screen` (MODERATE). Each refines its risk per action in `assess_risk`.
- Backend route `app/backend/nexus_backend/routers/automation.py`: `GET /api/automation/status`, `/actions`, `/history`, `/classify` (read-only).
- Skills `skills/browser-automation/SKILL.md` and `skills/desktop-automation/SKILL.md`.
- Automation setting `NEXUS_AUTOMATION_MAX_HISTORY` (default 200).
- Tests: `tests/automation/*` (`conftest.py` with a `FakeWorker`, safety, log, facade, studio, tools, worker-actions) + `tests/backend/test_automation_api.py`; suite total **533 passing, 1 skipped** (Phase 8 adds 63).

### Changed - Phase 8 (2026-11-30)
- `core/tools/automation.py`: rewritten from the two Phase 5 tools (`browser_action`, `desktop_action`) into the eight granular tools above, all routed through the `core.automation` safety facades.
- `core/tools/__init__.py`: imports/exports the 8 automation classes; `build_registry` registers `AUTOMATION_TOOLS` (**66 tools total**).
- `tools/workers/browser_worker.py`: `BrowserSession` expanded to the full 26-action vocabulary.
- `tools/workers/desktop_worker.py`: expanded to the full 16-action vocabulary (right-click, mouse down/up, drag, launch app, windows).
- `core/execution/runtime.py`: `ToolRuntime` gained an `automation` field and `shutdown()` now closes the automation studio.
- `app/backend/nexus_backend/main.py`: builds the `AutomationStudio` at startup (when enabled), shares it via the tool runtime, logs `Automation studio ready: ...`, and **unregisters the 8 automation tools** when `NEXUS_AUTOMATION_ENABLED=false`.
- `app/backend/nexus_backend/routers/__init__.py`: mounts the automation router.
- `.env.example`: documents `NEXUS_AUTOMATION_MAX_HISTORY`.

### Fixed - Phase 8 (2026-11-30)
- `tools/workers/browser_worker.py`: the rewritten `_ACTIONS` mapped `"current_url"` to `_SESSION.current_url` but `BrowserSession` had no such method (`AttributeError` on first use). Added `current_url()` and a regression test (`test_browser_session_defines_every_dispatch_target`).
- `tests/backend/test_tools_api.py` asserted the removed tool name `browser_action`; updated to `browser_session`.

### Verified - Phase 8 (live, port 8765) (2026-11-30)
- `GET /api/automation/status` -> `enabled=true headless=true`, browser (26 actions), desktop (16 actions), 7 forbidden actions, empty log (`max=200`).
- `GET /api/automation/actions` -> `browser=26 desktop=16 forbidden=7`; `GET /api/automation/history` -> `enabled=true count=0`.
- `GET /api/automation/classify?kind=browser&action=navigate&url=https://bank.com/login` -> `risky=true sensitive="payment/auth flow"`.
- `GET /api/tools` -> **66 tools**, 8 automation tools registered. Full suite **533 passed, 1 skipped**.

### Added - Phase 7: Image Generation and Editing Studio (2026-11-29)
- `core/images/` package (a Pillow-based image engine with an optional OpenCV/Numpy bridge):
  - `engine.py`: `ImageEngine` — load/save every Pillow-supported format, `format_from_path`, `parse_color`, `inspect_image` (size/mode/format/orientation/alpha), `require_opencv`, and the Numpy/OpenCV array bridge.
  - `operations.py`: `ImageEditor` — resize (exact/single-axis/contain+pad), crop (out-of-bounds safe), rotate-expand, flip, convert (max-box/target-cover), enhance (grayscale/invert/pixel transforms), thumbnail.
  - `background.py`: chroma-key background removal plus OpenCV `grabCut`.
  - `profiles.py`: 15 named export profiles (e.g. `youtube_thumbnail` = 1280×720 JPEG cover); `capabilities.py`: 10 capability presets.
  - `providers.py`: `ImageProvider` ABC, `LocalCanvasProvider` (offline, always available) and `ComfyUIProvider` (HTTP; disabled until configured), behind an `ImageProviderManager`.
  - `generation.py`: `ImageGenerator` — `build_prompt`, `generate`, `batch_generate`, `generate_variations`, `inpaint`, `outpaint` (five modes).
  - `schemas.py`, `errors.py`, `studio.py` (`ImageStudio.create` — the single façade shared by all tools).
- `core/tools/images.py`: **18 image tools** (`IMAGE_TOOLS`) exposed through the Phase 5 `ToolRunner` pipeline.
- Backend route `app/backend/nexus_backend/routers/images.py`: `GET /api/images/status`, `/profiles`, `/capabilities`, `POST /api/images/inspect` (read-only; edits/generation run through `POST /api/tools/{name}/run`).
- Skills `skills/image-editing/SKILL.md` (17 permitted tools) and `skills/image-generation/SKILL.md` (13 permitted tools).
- Image settings `NEXUS_IMAGE_ENABLED`, `NEXUS_IMAGE_GENERATION_URL`, `NEXUS_IMAGE_DEFAULT_PROVIDER`; runtime dependencies `Pillow>=10.0`, `numpy>=1.26`, `opencv-python-headless>=4.8` (OpenCV optional).
- Tests: `tests/images/*` (`test_image_engine`, `test_image_operations`, `test_image_profiles_capabilities`, `test_image_generation`, `test_image_tools`) + `tests/backend/test_images_api.py`; suite total **470 passing** (Phase 7 adds 83).

### Changed - Phase 7 (2026-11-29)
- `core/tools/__init__.py`: `build_registry` now registers `IMAGE_TOOLS` (60 tools total).
- `core/execution/runtime.py`: `ToolRuntime` gained an `images` field and `shutdown()` now closes the image studio.
- `app/backend/nexus_backend/main.py`: builds the `ImageStudio` at startup (when enabled), shares it via the tool runtime, logs `Image studio ready: ...`, and **unregisters the 18 image tools** from the registry when `NEXUS_IMAGE_ENABLED=false`.
- `app/backend/nexus_backend/routers/__init__.py`: mounts the images router.
- `.env.example`: documents the Phase 7 image settings.

### Fixed - Phase 7 (2026-11-29)
- `core/tools/__init__.py` referenced `IMAGE_TOOLS` in `__all__`/`build_registry` without importing it, so `import core.tools` raised `ImportError`; re-applied `from .images import IMAGE_TOOLS`.
- `app/backend/nexus_backend/main.py`: `images` was bound only inside the enabled-flag branch but used unconditionally in the `ToolRuntime(...)` constructor (`NameError` when `NEXUS_IMAGE_ENABLED=false`); now initialised alongside `browser = desktop = media = images = None`.
- Pytest collection clash (`tests/images/test_engine.py` / `test_operations.py` / `test_profiles_capabilities.py` vs `tests/llm`/`tests/media` basenames) resolved by renaming to `test_image_engine.py` / `test_image_operations.py` / `test_image_profiles_capabilities.py`.

### Verified - Phase 7 (live, port 8000) (2026-11-29)
- Startup logged `Image studio ready: pillow=13.0.0, opencv=True, 15 profile(s), 10 capability(ies), provider=local-canvas` and `Agent ready: 60 tool(s), 6 skill(s)`.
- `GET /api/images/status` → `enabled=true available=true pillow=13.0.0 opencv=True profiles=15 caps=10 provider=local-canvas`; `/profiles` → 15; `/capabilities?kind=edit` → 4.
- `POST /api/tools/generate_image/run` → `ok=true approval=auto` producing `outputs/images/live-gen.png` (256×256); `POST /api/images/inspect` → `PNG 256×256`.
- **End-to-end agent run:** `POST /api/agent/run` with a two-tool image task → `status=completed`, `tool_calls=2`, `skills=image-editing,image-generation`; artifact `agent-gen.png` (PNG 256×256) confirmed on disk. Full suite **470 passed, 1 skipped**.

### Added - Phase 6: Video and Media Studio (2026-11-29)
- `core/media/` package (local FFmpeg-based video & media engine):
  - `ffmpeg.py`: `FFmpegClient` (argv-list invocation — never a shell string; `-progress` streaming; `escape_filter_path`) and `ProcessResult`.
  - `probe.py`: media inspection via `ffprobe` (streams, duration, format, kind).
  - `operations.py`: `MediaEditor` — trim, merge, crop, resize, set-aspect, extract/replace audio, add background music, clean audio, compress, thumbnail, convert, add transition.
  - `render.py`: `RenderManager` — background render jobs with live progress, status and cancellation.
  - `assemble.py`: `VideoAssembler` — compose a storyboard (image assets + voiceover + subtitles) into a rendered short.
  - `assets.py`: `TitleCardProvider`, `StickFigureProvider`, `ComfyUIProvider` (optional), `AssetManager`, `find_system_font`.
  - `tts.py`: `EdgeTTSProvider` (online neural voices, no API key; default `en-US-AriaNeural`) and `TTSManager`.
  - `subtitles.py`: SRT/VTT generation, burn-in and soft-mux.
  - `storyboard.py`: storyboard planning; `capabilities.py`: 11 capability presets; `profiles.py`: 8 export profiles; `schemas.py`, `errors.py`, `studio.py` (`MediaStudio.create`).
- `core/tools/media.py`: **26 media tools** (`MEDIA_TOOLS`) exposed through the Phase 5 `ToolRunner` pipeline.
- Backend route `app/backend/nexus_backend/routers/media.py`: `GET /api/media/status`, `/profiles`, `/capabilities`, `POST /api/media/inspect`, `GET /api/media/renders`, `/renders/{job_id}`, `POST /renders/{job_id}/cancel`.
- Skill `skills/video-editing/SKILL.md` v2.0.0 (media tools + `ffmpeg`/`ffprobe` dependencies).
- Media settings `NEXUS_MEDIA_ENABLED`, `NEXUS_COMFYUI_URL`, `NEXUS_DEFAULT_TTS_VOICE`; runtime dependency `edge-tts>=6.1`.
- Tests: `tests/media/*` (`test_media_engine`, `test_media_tools`, `test_operations`, `test_profiles_capabilities`, `test_render`, `test_studio_assemble`, `test_subtitles`, `test_tts_assets`) + `tests/backend/test_media_api.py`.

### Changed - Phase 6 (2026-11-29)
- `app/backend/nexus_backend/main.py`: builds the `MediaStudio` at startup (when enabled), shares it via the tool runtime, logs `Media studio ready: ...`, and now **unregisters the 26 media tools** from the registry when `NEXUS_MEDIA_ENABLED=false`.
- `app/backend/nexus_backend/routers/__init__.py`: mounts the media router.
- `core/tools/__init__.py`: `build_registry` now registers `MEDIA_TOOLS` (42 tools total).
- `.env.example`: documents the Phase 4 (skills), Phase 5 (permissions/limits/feature switches) and Phase 6 (media) settings.

### Fixed - Phase 6 (2026-11-29)
- `edge-tts` dependency was declared but not installed, leaving `text_to_speech`/`assemble_video` voiceovers permanently unavailable; installed `edge-tts 7.4.1` (now `available` at startup, `tts=edge`).
- Disabling the media studio only guarded the `/api/media/*` routes; the media tools remained callable via `/api/tools`. They are now unregistered from the registry (regression assertion added to `test_media_disabled_status_and_guard`).
- `VideoAssembler.build` always called `merge()`, which requires ≥2 clips, so a **single-scene** storyboard crashed ("merge requires at least two input files"). One scene is now used directly (`assemble.py`); regression test `test_assemble_single_scene_storyboard` added.
- `AssembleVideoTool` passed `result.output` (a `str`) to `_relative()`, which called `Path.relative_to` and crashed ("'str' object has no attribute 'relative_to'") **after** the video was successfully rendered. `_relative()` now accepts `Path | str`; regression test `test_assemble_video_tool_single_scene` added.

### Verified - Phase 6 (live, port 8765) (2026-11-29)
- Startup logged `Media studio ready: ffmpeg=available, 8 export profile(s), 11 capability(ies), tts=edge` and `Agent ready: 42 tool(s), 4 skill(s), policy=GuardedPolicy`.
- `GET /api/media/status` → `enabled=true`, `ffmpeg.available=true`; `/profiles` → 8; `/capabilities` → 11; `/api/tools?category=media` → 26.
- **End-to-end edit:** a generated 3 s test clip trimmed via `POST /api/tools/trim_video/run` (`{start:0.5, duration:1.5}`) → `ok=true`; the output MP4 **exists** and `ffprobe` reports `duration=1.500000`, `codec=h264`, `640x360`. Full suite **385 passed, 1 skipped**.

### Added - Phase 5: Tool Execution and Permission System (2026-11-29)
- `core/permissions/` package (controlled access to the computer):
  - `risk.py`: risk assessment helpers (`ToolCallRisk`, risk scoring for shell/python/delete/upload calls) and `redact_arguments` (recursive secret masking → `***redacted***`).
  - `approvals.py`: `ApprovalRequest`, `ApprovalRecord`/`.summary`, `ApprovalDecision`, `ApprovalBroker` (interactive wait, `approval_request`/`approval_resolved` events, timeout → `EXPIRED`), `ApprovalHistory`.
  - `manager.py`: `PermissionManager` (modes guard/auto/read_only/ask/deny, risk threshold, denied/allowed tool lists) and `PolicyPermissions` (adapts a bare policy to the permissions interface).
- `core/execution/` package (a controlled execution engine):
  - `engine.py`: `ExecutionEngine` — isolated subprocess execution (`run_command`, `run_python`, `spawn_worker`).
  - `runner.py`: `ToolRunner.run_call` — the single controlled pipeline (registry lookup → `validate_arguments` → `assess_risk` → policy `evaluate` → `ApprovalBroker.request` → `_run_tool` with timeout/retry/`validate_result` → audit).
  - `limits.py`: `ExecutionLimits` (per-call timeout, output cap, `max_processes`).
  - `processes.py`: `ProcessRegistry` with `ProcessKind` (command/python/browser/desktop) and `ProcessStatus` (running/done/failed/timed_out/cancelled).
  - `audit.py`: `AuditLog` recording every executed operation.
  - `workers.py`: `PersistentWorker` — JSON-line client for long-lived worker processes.
- `core/tools/` additions: `validation.py` (`validate_arguments`, `validate_result`), `paths.py` (`resolve_within` — workspace containment), `files.py` (six filesystem tools + `FILESYSTEM_TOOLS`), `exec.py` (`RunCommandTool`, `RunPythonTool`), `automation.py` (`BrowserActionTool`, `DesktopActionTool`, `list_processes`, `kill_process`).
- `tools/workers/`: `protocol.py` (worker message protocol), `browser_worker.py` (Playwright), `desktop_worker.py` (PyAutoGUI / Windows automation).
- Policies added: `GuardedPolicy` (risk-based: auto-approve safe calls, hold genuinely risky ones), `ReadOnlyPolicy` (`core/permissions/policy.py`).
- Backend routes: `app/backend/nexus_backend/routers/permissions.py` (`GET/PUT /api/permissions`, `GET /api/permissions/approvals`, `POST /api/permissions/approvals/{id}/resolve`, `GET /api/permissions/approvals/history`, `GET /api/permissions/audit`) and `routers/tools.py` (`GET /api/tools`, `/api/tools/categories`, `/api/tools/search`, `GET /api/tools/{name}`, `POST /api/tools/{name}/run`).
- `ToolError` JSON envelope handler + status mapping (409/422/400).
- Permission settings: `NEXUS_PERMISSIONS_MODE`, `NEXUS_PERMISSIONS_AUTO_APPROVE_MAX`, `NEXUS_PERMISSIONS_DENIED_TOOLS`, `NEXUS_PERMISSIONS_ALLOWED_TOOLS`, `NEXUS_PERMISSION_APPROVAL_TIMEOUT`.
- Tests: `tests/permissions/test_approvals.py`, `tests/tools/test_validation.py`, `tests/tools/test_files.py`, `tests/execution/test_execution_engine.py`, `tests/execution/test_runner.py`, `tests/backend/test_permissions_api.py`, `tests/backend/test_tools_api.py`; suite total **305 passing** (Phase 5 adds 112).

### Changed - Phase 5 (2026-11-29)
- `core/tools/base.py`: `Tool`/`ToolSpec` gained `category`, `level` (`PermissionLevel`), `assess_risk`, and `validate_arguments`/`validate_result` hooks; `ToolResult` helpers expanded.
- `core/tools/registry.py`: full assembly (`build_registry`, 16 tools), category grouping, search and `describe`/`schemas`.
- `core/executor/executor.py`: tool calls now route through the single `ToolRunner.run_call` pipeline instead of executing tools directly.
- `core/agent/brain.py`: owns the `ToolRunner`, threads the `CancellationToken`, and surfaces `approval_request`/`approval_resolved` events during a run.
- `app/backend/nexus_backend/main.py`: builds and owns `ExecutionEngine`, `ProcessRegistry`, `PermissionManager`, `ToolRunner` and the assembled registry; logs `Agent ready: 16 tool(s), 4 skill(s), policy=GuardedPolicy`; closes the engine on shutdown.
- `app/backend/nexus_backend/config_manager.py` + `.env`/`.env.example`: permission-mode configuration.
- `app/backend/nexus_backend/routers/__init__.py`: mounts the permissions + tools routers.

### Fixed - Phase 5 (2026-11-29)
- Approval timeout now records a terminal `EXPIRED` state (was: fell through to `REQUIRE_APPROVAL`) so non-interactive callers get a definitive result.
- `redact_arguments` now recurses into nested dicts/lists so nested secrets never reach approval payloads.
- Pytest collection clash (`tests/execution/test_engine.py` vs `tests/llm/test_engine.py`) resolved by renaming to `test_execution_engine.py`.

### Verified - Phase 5 (live, port 8766) (2026-11-29)
- Startup logged `Agent ready: 16 tool(s), 4 skill(s), policy=GuardedPolicy`.
- `GET /api/permissions` → `mode=guard`, `GuardedPolicy`, `auto_approve_max=MODERATE`; `GET /api/tools` → 16 tools; categories automation(2)/compute(2)/filesystem(8)/execution(4).
- `POST /api/tools/calculate/run` → `ok=true`, `approval=auto` (SAFE); `POST /api/tools/write_file/run` → `ok=true`, `approval=auto` (MODERATE) and present in the audit log.
- `POST /api/tools/run_command/run` (`echo hi`) → **held for approval** (`status=pending`, level `HIGH`, risk reason surfaced), listed in `/api/permissions/approvals` + `/approvals/history` — i.e. Nexus requests permission, waits for approval, runs authorized operations, and reports results.

### Added - Phase 4: Universal Skills System (2026-11-29)
- `core/skills/` package (a modular skills engine that expands Nexus without changing the core):
  - `parser.py`: `SKILL.md` format — YAML front-matter + Markdown instructions (`split_front_matter`, `parse_skill_meta`, `parse_skill_md`).
  - `schemas.py`: `SkillMeta`, `SkillPermissions` (tools/filesystem/network), `Skill`, `SkillSummary`, `SkillMatch`, `SkillDependency`/`DependencyKind`, `SkillValidation`, `SkillCheck`, `SkillTestReport` (strict models, `extra="forbid"`).
  - `versioning.py`: minimal SemVer 2.0.0 (`parse_version`, `is_valid_version`, `compare_versions`).
  - `dependencies.py`: `resolve_dependencies` across tools / skills / python packages / external commands, and `unmet`.
  - `registry.py`: `SkillRegistry` (register/get/subset/permitted-tools/describe/summaries).
  - `selector.py`: `SkillSelector` — deterministic weighted keyword selection (no model call).
  - `loader.py`: `SkillLoader` — recursive discovery, load, validate, `create`, `install`, `update`, `remove`, `test`, and gated `load_provided_tools`.
  - `errors.py`: `SkillError` hierarchy (`SkillValidationError`, `SkillNotFoundError`, `SkillInstallError`, `SkillDependencyError`).
- Example skills: `skills/research`, `skills/coding`, `skills/video-editing` (declares an `ffmpeg` command dependency) and `skills/custom-skills/text-tools` (provides `count_words` + `slugify_text` via `tools.py`).
- Backend routes (`app/backend/nexus_backend/routers/skills.py`): `GET /api/skills`, `GET /api/skills/{id}`, `GET /api/skills/select`, `POST /api/skills/{id}/test`, `POST /api/skills`, `POST /api/skills/install`, `POST /api/skills/{id}/update`, `DELETE /api/skills/{id}`. Create/install/update/remove require `confirm=true`.
- Tests: `tests/skills/test_skills_core.py`, `tests/skills/test_loader.py`, `tests/skills/test_agent_skills.py`, `tests/backend/test_skills_api.py`; suite total **193 passing**.

### Changed - Phase 4 (2026-11-29)
- `core/agent/brain.py`: the `Agent` now owns a `SkillLoader`/`SkillRegistry`/`SkillSelector`; per-run it selects skills, **scopes the executor's tool set to the selected skills' permitted tools** (skills can only restrict, never expand), injects skill instructions into the system prompt, and emits a `skills` event + `warning`s.
- `core/agent/schemas.py`: `AgentResult` gained `skills: list[SkillMatch]`.
- `app/backend/nexus_backend/config_manager.py`: added `NEXUS_SKILLS_ENABLED`, `NEXUS_SKILLS_ALLOW_CODE`, `NEXUS_SKILLS_MAX`, `NEXUS_SKILLS_MIN_SCORE`.
- `app/backend/nexus_backend/main.py`: builds the `SkillLoader`, discovers skills at startup, passes them to the `Agent`, and exposes the loader on `app.state`.
- `app/backend/nexus_backend/errors.py`: added a `SkillError` JSON envelope handler (+ 404/422/409/400 status mapping).
- `app/backend/nexus_backend/routers/__init__.py`: mounts the skills router.

### Fixed - Phase 4 (2026-11-29)
- Skill discovery previously scanned only top-level directories, so categorised skills (e.g. `skills/custom-skills/text-tools`) were never found. `SkillLoader.discover()` is now recursive and a `_locate(skill_id)` helper finds installed skills anywhere under the root (used by `install`/`update`/`remove`).

### Verified - Phase 4 (live, Groq) (2026-11-29)
- Startup logged `Agent ready: 4 tool(s), 4 skill(s)`.
- `GET /api/skills` returned `coding`, `research`, `text-tools`, `video-editing` (all valid, dependencies resolved).
- `GET /api/skills/select` matched `video-editing` for a video-trim query; `POST /api/skills/research/test` returned `ok=true`.
- Live agent run "Research task: list the files in the workspace root and summarise what you find." → `status=completed`, `skills=[research, coding]`, and only the **permitted** tools (`list_files`, `read_file`) were invoked.

### Added - Phase 3: Agent Brain and Planning Engine (2026-11-29)
- `core/runtime.py`: cooperative cancellation primitives (`CancellationToken`, `AgentCancelled`).
- `core/llm/jsonx.py`: `extract_json` — robust JSON extraction from model output wrapped in prose/markdown fences.
- `core/tools/`: tool abstraction and registry — `ToolSpec`, `ToolResult`, `parse_arguments` (`base.py`), error types (`errors.py`), `ToolRegistry` (`registry.py`), and safe built-ins `CalculatorTool`, `CurrentTimeTool`, `ListFilesTool`, `ReadFileTool` + `default_registry` (`builtin.py`).
- `core/permissions/`: `PermissionLevel` (SAFE/LOW/MODERATE/HIGH/CRITICAL), `Decision` (ALLOW/DENY/REQUIRE_APPROVAL) (`base.py`), and policies `DefaultPolicy`, `AllowAllPolicy`, `DenyAllPolicy` (`policy.py`).
- `core/planner/`: `TaskPlanner` with `TaskUnderstanding`, `TaskType` classification, `SubTask` decomposition, `Plan` schema and prompts; deterministic fallback when the model is unavailable.
- `core/executor/`: ReAct-style `ToolExecutor` — per-step model turn → tool call → observation, tool-result processing, retry/error recovery, execution limits, progress events, cancellation.
- `core/agent/`: `Agent` orchestrator (`brain.py`) with system prompt, `ConversationContext`, `Verifier`, structured `AgentEvent`s and `RunRegistry`.
- Backend routes: `/api/agent/tools`, `/api/agent/limits`, `/api/agent/run`, `/api/agent/stream` (SSE), `/api/agent/runs/{run_id}/cancel`.
- Tests: `tests/tools`, `tests/permissions`, `tests/planner`, `tests/llm/test_tool_calling.py`, `tests/executor`, `tests/agent`, `tests/backend/test_agent_api.py`; suite total **139 passing**.
- `.env.example`: agent limit settings (max steps, per-step tool-call budget, wall-clock timeout).

### Changed - Phase 3 (2026-11-29)
- `core/llm/schemas.py`: added `ToolCall`/`ToolCallFunction` and tool fields on `ChatMessage`/`ChatRequest`/`ChatResponse`.
- `core/llm/providers/openai_compatible.py`: sends `tools`, parses `tool_calls`, and serialises tool-role messages.
- `app/backend/nexus_backend/main.py`: builds and mounts the `Agent` on `app.state` and exposes tool/limit metadata.
- `app/backend/nexus_backend/routers/__init__.py`: mounts the agent router.
- `app/backend/requirements.txt`: added `tzdata>=2024.1` (Windows has no system tz database).
- `tests/conftest.py`: mock tool-call responses plus `ScriptedManager` and `make_response`/`chat_response` fixtures.

### Fixed - Phase 3 (2026-11-29)
- `core/agent/brain.py` built `AgentEvent` with positional arguments (12 sites); `AgentEvent` is a pydantic model, so live runs raised `TypeError`. Converted all to keyword construction.
- `CurrentTimeTool` with a named timezone raised `ModuleNotFoundError: tzdata` on Windows; fixed by adding/installing `tzdata`.
- **Provider routing:** `resolve_target` prefers a matching `task_models` entry over the default provider; `config/providers.json` still routed every task to the broken `ollama`, so agent runs failed with HTTP 500. Repointed `default_provider` + `task_models` to `groq`/Groq models.
- `AgentEvent` positional-arg bug (above) is a production defect; the planner test-harness string/`ChatResponse` mismatch was test-only.

### Verified - Phase 3 (live, Groq) (2026-11-29)
- `POST /api/providers/groq/test` -> `Connected. 11 model(s) available.`
- Multi-step agent run (`calculate` + `current_time`) completed: `status=completed`,
  `tool_calls=2`, results `400` and `2026-11-29T15:10:26+05:30`.
- HTTP API verified end-to-end: `/api/agent/tools`, `/api/agent/limits`,
  `POST /api/agent/run`, `POST /api/agent/stream` (SSE).

### Added - Phase 2: Multi-Provider AI Engine (2026-11-29)
- `core/llm/schemas.py`: unified provider request/response models (`ChatMessage`,
  `ChatRequest`, `ChatResponse`, `StreamEvent`, `ModelInfo`, `ProviderInfo`,
  `ProviderTestResult`).
- `core/llm/errors.py`: provider error hierarchy (`ProviderError`, `AuthError`,
  `RateLimitError`, `TimeoutError`, `ConnectionError`, `ModelNotFoundError`, ...).
- `core/llm/registry.py`: default provider catalogue + `load_provider_settings`
  (reads `config/providers.json`); non-secret config persisted there.
- `core/llm/transport.py`: async httpx transport with retry/backoff, rate-limit
  handling, timeouts, and upstream error-body surfacing.
- `core/llm/providers/base.py`: `BaseProvider` abstract interface (chat, stream,
  list_models, test_connection).
- `core/llm/providers/openai_compatible.py`: OpenAI-compatible provider (covers
  Groq, OpenRouter, FreeLLM and custom endpoints).
- `core/llm/providers/ollama.py`: Ollama provider — native `/api/tags` discovery
  + OpenAI-compatible `/v1` chat.
- `core/llm/manager.py`: `ProviderManager` — one provider instance per config,
  API-key resolution (runtime override or env var), routing (explicit → task
  mapping → default), per-provider status, default provider/model switching
  (persisted).
- Backend routes: `/api/providers` (list, get, test, models, task table),
  `/api/providers/{id}/key` (set/clear, writes to git-ignored `.env`),
  `/api/providers/default`, `/api/providers/{id}/model`, `/api/chat`,
  `/api/chat/stream` (SSE).
- `provider_error` JSON envelope handler + status mapping (auth→401,
  rate-limit→429, timeout→504, connection→502, not-found→404).
- Provider settings in `config_manager.py` (base URLs, keys, default
  provider/model, timeout, retries) + `.env` / `.env.example` entries.
- Tests: `tests/llm/test_engine.py` (27) and `tests/backend/test_providers_api.py`
  (12); suite total 54 passing.

### Changed - Phase 2 (2026-11-29)
- `app/backend/nexus_backend/main.py`: builds and owns `ProviderManager` in the
  app factory, exposes it on `app.state`, logs readiness and closes it on shutdown.
- `routers/__init__.py`: mounts the provider and chat routers.
- `requirements.txt`: added `httpx>=0.27,<1.0`.

### Fixed - Phase 2 (2026-11-29)
- `OpenAICompatibleProvider` now subclasses `BaseProvider` (was missing its base
  and constructor, so instantiation failed).
- `transport.py` now includes the upstream error body (truncated) in 429/5xx
  messages, so provider failures are diagnosable.
- Model switching now reaches the live provider even when a base-URL override is
  applied (previously held a stale config copy).

### Added - Phase 1: Nexus Core Architecture (2026-11-28)
- FastAPI backend application factory with startup/shutdown lifespan handlers.
- `config_manager.py`: pydantic-settings based configuration with `.env` support
  and environment validation.
- `logger.py`: centralised console + rotating-file logging with a secret-redaction
  filter (API keys / bearer tokens never reach the log).
- `workspace.py`: project-root path management and filesystem containment checks.
- `database.py`: SQLAlchemy 2.0 SQLite connection, schema init and schema versioning.
- `health.py`: `/api/health` liveness and `/api/health/full` readiness endpoints.
- `errors.py`: consistent JSON error envelopes for HTTP, validation and unhandled errors.
- `routers/` package: API routing aggregation point for future phases.
- Backend dependency manifests and a pytest suite (15 tests, all passing).

### Fixed - Phase 1 (2026-11-28)
- `Database.initialize()` no longer fails on repeated startups; metadata writes are
  now upserts (was: `UNIQUE constraint failed: app_meta.key`).
- Initialised the local `.env` file (git-ignored, keys blank).

### Added - Phase 0: Environment Preparation (2026-11-28)
- Created the full Nexus project directory structure per the roadmap.
- Created Python virtual environment at `Nexus\.venv` (Python 3.13.14).
- Initialized the Git repository.
- Added `.gitignore` (secrets, venv, caches, generated outputs, build artifacts).
- Added `.env.example` (placeholder-only provider configuration).
- Added `scripts/env.ps1` to redirect pip/npm/Cargo/HF/Torch/Ollama caches to D:.
- Added documentation: `Nexus-Roadmap.md`, `Nexus-Architecture.md`,
  `Nexus-Progress.md`, `CHANGELOG.md`.

### Fixed - Phase 0 (2026-11-28)
- Configured the Rust default toolchain (`1.89-x86_64-pc-windows-msvc`) so
  `cargo` and `rustc` execute (needed for the Tauri desktop shell in Phase 11).

### Notes - Phase 0
- Project root confirmed as `D:\YT_Shorts\Nexus` (roadmap contained two
  conflicting paths: header `D:\MyAI` vs footer `D:\Yt_shorts\Nexus`).
- C: drive has ~1 GB free; all heavy data is directed to D:.
