# Nexus - Architecture

**Project:** Nexus - Personal AI Agent
**Root:** `D:\YT_Shorts\Nexus`
**Platform:** Windows 11 (desktop)
**Doc status:** Living document - updated at the end of every phase.

---

## 1. Purpose

Nexus is a modular, local-first, approval-based personal AI agent. It reasons,
plans, uses tools and skills, creates media and documents, and operates
with explicit user approval before any sensitive action.

The master specification is [Nexus-Roadmap.md](./Nexus-Roadmap.md).

---

## 2. Technology Stack

| Layer | Technology |
|---|---|
| Desktop shell | Tauri 2 (Rust) |
| Frontend | React + TypeScript (Vite) |
| Backend | Python + FastAPI |
| Agent engine | Custom orchestration (LangGraph optional later) |
| AI integration | OpenAI-compatible provider interface |
| Local AI | Ollama |
| Database | SQLite |
| Skills | `SKILL.md`-based architecture |
| Browser automation | Playwright |
| Desktop automation | PyAutoGUI / Windows automation |
| Media | FFmpeg, MoviePy, Remotion, Pillow, OpenCV |
| Packaging | Tauri Windows installer |

---

## 3. High-Level Architecture

```
+-------------------------------------------------------------+
|  Tauri 2 desktop shell (React + TypeScript frontend)        |
|   Chat | Projects | Skills | Media Studio | Files | Tasks   |
|   Providers | Settings | Logs                               |
+---------------------------+---------------------------------+
                            | HTTP / WebSocket (localhost)
                            v
+-------------------------------------------------------------+
|  FastAPI backend (Python)                                    |
|                                                              |
|   core/agent       core/planner     core/executor            |
|   core/llm         core/tools       core/permissions         |
|   core/memory                                                |
|                                                              |
|   integrations/providers   integrations/media                |
|   integrations/browser     integrations/external-apps        |
|                                                              |
|   skills/  (SKILL.md packages)                               |
+---------------------------+---------------------------------+
                            |
              +-------------+-------------+
              v             v             v
          SQLite        Cloud AI      Local tools
          (memory)      providers     (Ollama, FFmpeg, ...)
```

The backend owns all logic, storage and executions. The frontend is a thin,
reactive client. This keeps heavy work (media, execution) inside the Python
process and out of the Tauri/WebView layer.

---

## 4. Directory Layout

Follows roadmap section 4:

```
Nexus/
|- app/        frontend | backend | desktop
|- core/       agent | planner | executor | llm | skills | tools | permissions | execution | media | images | documents | automation | memory | backup | security | autonomy
|- skills/     modular SKILL.md capability packages
|- integrations/ providers | media | browser | external-apps
|- tools/      ffmpeg | scripts | workers
|- projects/   user projects (data)
|- outputs/    videos | images | audio | documents | presentations | code
|- models/     local model storage (Ollama blobs, etc.)
|- database/   SQLite files
|- config/     non-secret configuration
|- logs/       runtime logs
|- tests/      automated tests
|- docs/       documentation (this folder)
|- scripts/    developer helper scripts (env.ps1, etc.)
```

---

## 5. Key Engineering Decisions (Phase 0)

These decisions were made during Phase 0 and must be honoured later.

1. **Project root = `D:\YT_Shorts\Nexus`.**
   The roadmap header said `D:\MyAI` while the footer (line 1038) said
   `D:\Yt_shorts\Nexus`. The user confirmed the real root is
   **`D:\YT_Shorts\Nexus`**. All paths use this root.

2. **All large caches/artifacts live on D:.**
   The C: drive has almost no free space (~1 GB). `scripts/env.ps1` redirects
   pip, npm, Cargo target, HuggingFace, Torch caches and Ollama models to D:.
   No phase may intentionally place heavy data on C:.

3. **Rust toolchain.**
   `rustup` and toolchain `1.89-x86_64-pc-windows-msvc` were present but no
   default was set (so `cargo`/`rustc` failed). Default was set during Phase 0.
   Tauri (Phase 11) requires a working Rust toolchain + MSVC (VS 2022 present).

4. **Python is the Windows Store build (3.13.14).**
   Workable for FastAPI. The project venv lives at `Nexus\.venv`. If a
   concrete incompatibility appears (e.g. tooling that rejects Store Python),
   replace it with a dedicated install on D: - documented and approved first.

5. **Secrets never in code or Git.**
   `.env` holds secrets and is git-ignored. `.env.example` holds placeholders
   only. Provider keys are configured at runtime.

6. **Approval-based autonomy.**
   Nexus may reason/plan autonomously but must request explicit approval for
   sensitive actions (Level 3: shell, installs, deletes, uploads, etc.).

---

## 6. Backend Module Map (Phase 1)

The FastAPI backend lives in `app/backend/nexus_backend/`:

| Module | Responsibility |
|---|---|
| `config_manager.py` | `Settings` (pydantic-settings): `.env` + env vars, validation, derived paths (`db_path`, `cors_origins`). |
| `logger.py` | `nexus` logger: console + rotating file handler, secret-redaction filter. |
| `workspace.py` | `Workspace`: project-root path helpers, structure creation, containment checks. |
| `database.py` | `Database`: SQLAlchemy 2.0 engine, session factory, idempotent init, schema version. |
| `health.py` | `/api/health` (liveness) and `/api/health/full` (readiness) routes + check logic. |
| `errors.py` | JSON error envelopes for HTTP, validation and unhandled exceptions. |
| `routers/__init__.py` | `api_router` aggregation point for all feature routers. |
| `main.py` | App factory, lifespan (startup/shutdown), CORS, router mounting. |

### Backend decisions

- **SQLAlchemy 2.0 (sync engine)** chosen for SQLite: robust, expressive, and the
  stable base for the memory/relational data of later phases (Phase 10). SQLite runs
  in WAL mode with foreign keys enabled.
- **Idempotent initialisation**: `Database.initialize()` upserts metadata rows so the
  backend can restart repeatedly without error (verified by regression test).
- **Consistent error envelope**: every error response is
  `{"error": {"type", "status", "message", "path", ...}}` so the frontend has one
  shape to handle.
- **Secrets never logged**: the logging filter redacts API-key/bearer patterns.
- **Dev-only debug route** `/api/debug/boom` exists solely to exercise the 500 path
  and is registered only when `NEXUS_ENV=development`.

---

## 7. LLM Engine Module Map (Phase 2)

The multi-provider AI engine lives in `core/llm/` and is framework-agnostic
(no FastAPI imports), so it can be reused by the agent brain (Phase 3) and by
CLI/worker processes.

```
core/llm/
|- schemas.py        unified request/response + info models
|- errors.py         provider error hierarchy
|- registry.py       default provider catalogue + providers.json loader
|- transport.py      async httpx transport (retry/backoff/rate-limit/timeout)
|- manager.py        ProviderManager - routing, keys, status, defaults
|- providers/
   |- base.py              BaseProvider ABC
   |- openai_compatible.py OpenAI-compatible provider adapter
   |- ollama.py            Ollama provider (native discovery + /v1 chat)
```

| Module | Responsibility |
|---|---|
| `schemas.py` | `ChatMessage`, `ChatRequest`, `ChatResponse`, `StreamEvent`, `ModelInfo`, `ProviderInfo`, `ProviderTestResult`. |
| `errors.py` | `ProviderError` and subclasses; carries provider id + retryable flag. |
| `registry.py` | `ProviderConfig` catalogue, defaults, `load_provider_settings` / persist to `config/providers.json` (never secrets). |
| `transport.py` | `HttpTransport`: async JSON + SSE over httpx with retry/backoff, 429 handling, timeouts, error-body surfacing. |
| `manager.py` | `ProviderManager`: builds/caches providers, resolves API keys (runtime override → env var), routes requests (explicit → task → default), tracks status, switches defaults. |
| `providers/openai_compatible.py` | Chat/stream/list-models for any OpenAI-compatible endpoint. |
| `providers/ollama.py` | Native `/api/tags` model discovery + OpenAI-compatible `/v1` chat. |

### Backend integration

`app/backend/nexus_backend/routers/providers.py` and `chat.py` expose the engine
over HTTP. The manager instance is created in `main.py`'s app factory, stored on
`app.state.provider_manager`, and closed on shutdown.

| Route | Purpose |
|---|---|
| `GET /api/providers` | List providers (config + status). |
| `GET /api/providers/{id}` | Single provider info. |
| `POST /api/providers/{id}/test` | Live connection test + model count. |
| `GET /api/providers/models` | Models across all enabled providers. |
| `GET /api/providers/{id}/models` | Models for one provider. |
| `GET /api/providers/tasks` | Task → model routing table. |
| `PUT /api/providers/{id}/key` | Set API key (written to git-ignored `.env`). |
| `DELETE /api/providers/{id}/key` | Clear API key. |
| `PUT /api/providers/default` | Set default provider. |
| `PUT /api/providers/{id}/model` | Set a provider's default model. |
| `POST /api/chat` | Non-streaming chat completion. |
| `POST /api/chat/stream` | SSE streaming chat completion. |

### Phase 2 decisions

- **One adapter, many providers**: Groq, OpenRouter, FreeLLM and any custom
  endpoint share the OpenAI-compatible adapter; only Ollama needs native
  handling (for `/api/tags` discovery).
- **Secrets only via env**: `config/providers.json` stores non-secret config;
  keys live in `.env` (git-ignored) or runtime overrides, never in JSON or logs.
- **No keys hardcoded**: every key is resolved from the environment at call time.
- **Provider-agnostic streaming**: both adapters emit the same `StreamEvent`
  sequence (`start` → `delta*` → `done`), so the frontend has one shape to render.

---

## 8. Agent Brain Module Map (Phase 3)

Phase 3 turns the LLM engine into an actual agent. Like `core/llm/`, every
module here is framework-agnostic (no FastAPI imports) so the brain can be
driven by the HTTP API, a CLI or a background worker.

```
core/
|- runtime.py            CancellationToken + AgentCancelled (shared)
|- tools/                tool abstraction + registry + safe built-ins
|  |- base.py            Tool, ToolSpec, ToolContext, ToolResult, parse_arguments
|  |- registry.py        ToolRegistry (register/lookup/schemas/subset)
|  |- builtin.py         CalculatorTool, CurrentTimeTool, ListFilesTool, ReadFileTool
|  |- errors.py          ToolError hierarchy
|- permissions/          approval model
|  |- base.py            PermissionLevel, Decision, PermissionRequest/Decision
|  |- policy.py          PermissionPolicy ABC, DefaultPolicy, AllowAll/DenyAll
|- planner/              understanding -> classification -> decomposition
|  |- schemas.py         TaskUnderstanding, TaskClassification, Plan, PlanStep
|  |- prompts.py         JSON-only planning prompts
|  |- planner.py         TaskPlanner (+ deterministic fallbacks)
|- executor/
|  |- schemas.py         ExecutionLimits, StepResult, ExecutionOutcome, ExecutorEvent
|  |- executor.py        Executor - bounded ReAct loop over a Plan
|- agent/
   |- prompts.py         system prompt builder (injects the tool list)
   |- context.py         ConversationContext (bounded history)
   |- schemas.py         AgentRequest, AgentEvent, AgentResult, AgentStatus
   |- verifier.py        Verifier - did the run actually achieve the goal?
   |- brain.py           Agent + RunRegistry (orchestration + cancellation)
```

| Module | Responsibility |
|---|---|
| `runtime.py` | `CancellationToken` (cooperative cancel flag) and `AgentCancelled`. |
| `tools/base.py` | `Tool` ABC (`run`, `spec`, `openai_schema`, `timed_run`), `ToolContext`, `ToolResult`, `parse_arguments`. |
| `tools/registry.py` | `ToolRegistry`: register/unregister, lookup, OpenAI schemas, `subset`, `describe`. |
| `tools/builtin.py` | Safe built-ins (AST-restricted calculator, current time, workspace-contained list/read). |
| `permissions/base.py` | `PermissionLevel` (SAFE→CRITICAL), `Decision`, request/decision dataclasses. |
| `permissions/policy.py` | `DefaultPolicy` (threshold auto-approve), `AllowAllPolicy`, `DenyAllPolicy`. |
| `planner/schemas.py` | `TaskComplexity`, `TaskType`, `TaskUnderstanding`, `TaskClassification`, `Plan`, `PlanStep`. |
| `planner/planner.py` | `TaskPlanner`: `understand` → `classify` → `decompose` → `plan`, with deterministic fallbacks. |
| `executor/schemas.py` | `ExecutionLimits`, `StepStatus`, `CapturedToolCall`, `StepResult`, `ExecutionOutcome`, `ExecutorEvent`. |
| `executor/executor.py` | `Executor.execute_plan`: per-step ReAct loop, permission checks, retries, tool-call budget, cancellation, events. |
| `agent/prompts.py` | `build_system_prompt(tools_description)` and the base system prompt. |
| `agent/context.py` | `ConversationContext`: system prompt + trimmed history within a character budget. |
| `agent/verifier.py` | `Verifier`: LLM-judged completion with a heuristic fallback. |
| `agent/brain.py` | `Agent` (understand → classify → plan → execute → verify → deliver) and `RunRegistry`. |

### Agent workflow (implemented)

```
AgentRequest
  -> ConversationContext (system prompt + trimmed history)
  -> TaskPlanner.understand        (goal, constraints, requires_tools)
  -> TaskPlanner.classify          (type, complexity, needs_planning)
  -> TaskPlanner.decompose         (ordered PlanSteps, tool hints)
  -> Executor.execute_plan          per step: model <-> tools ReAct loop
       - PermissionPolicy.evaluate before every tool runs
       - tool-result processing (observations fed back as `tool` messages)
       - error recovery (retryable model/tool failures, iteration limits)
       - ExecutorEvent progress + cooperative cancellation
  -> Verifier.verify               (completed? summary + issues)
  -> AgentResult                   (status, output, steps, tool_calls, ...)
```

### Backend integration

`app/backend/nexus_backend/routers/agent.py` exposes the brain over HTTP. The
`Agent` instance is built in `main.py`'s app factory (tools = `default_registry()`,
policy = `DefaultPolicy`, limits from settings) and stored on `app.state.agent`.

| Route | Purpose |
|---|---|
| `GET /api/agent/tools` | List the tools the agent can call (with permission level). |
| `GET /api/agent/limits` | Current execution limits + the active permission policy. |
| `POST /api/agent/run` | Run the agent on a task; returns the full `AgentResult`. |
| `POST /api/agent/stream` | Run the agent; streams `AgentEvent`s as SSE. |
| `POST /api/agent/runs/{run_id}/cancel` | Request cancellation of an in-flight run. |

### Phase 3 decisions

- **Ports-and-adapters for tools.** The model only ever sees OpenAI
  function schemas (`Tool.openai_schema()`); tools implement a tiny `Tool.run`
  contract. Phase 5 (tool execution) and Phase 4 (skills) extend the same
  registry rather than replacing it.
- **Permissions before side effects.** `Executor._execute_tool_call` always asks
  the `PermissionPolicy` first; a denied or approval-required call is returned
  to the model as an observation instead of running. Phase 5 builds the full
  approval UX on this seam.
- **Bounded, predictable runs.** `ExecutionLimits` caps steps, iterations per
  step, tool calls, tool/model retries and wall-clock time; the agent also
  applies a top-level `asyncio.wait_for` timeout.
- **Deterministic fallbacks.** If the model returns unparseable JSON, the
  planner falls back to a single-step plan (and the original request as the
  goal), so the agent stays usable with weaker models.
- **Honest verification.** The `Verifier` asks the model whether the goal was
  actually met and reports issues; the agent reports `completed`/`partial`
  rather than claiming success.
- **Cooperative cancellation.** `CancellationToken` is checked between model
  calls, tool calls and steps; `RunRegistry` maps `run_id -> token` so the API
  can cancel a run it started.
- **Tool-calling thread through the LLM layer.** `ChatMessage`/`ChatRequest`/
  `ChatResponse` carry `tool_calls`/`tools`/`tool_choice`, and the
  OpenAI-compatible provider serializes/parses them, so any OpenAI-style
  provider (Groq/OpenRouter/custom) can drive the agent. Ollama reuses the same
  path via its OpenAI-compatible `/v1` endpoint.

---

## 9. Universal Skills System Module Map (Phase 4)

Phase 4 makes Nexus extensible without touching the core: a **skill** is a
self-contained folder with a `SKILL.md` (YAML front-matter + Markdown
instructions) that the agent discovers, understands, selects for a task and
uses to **restrict** which of its tools may be called. Like the rest of
`core/`, this package is framework-agnostic (no FastAPI imports).

```
core/skills/
|- errors.py         SkillError hierarchy (+ validation/not-found/install/dependency)
|- versioning.py     minimal SemVer 2.0.0 (parse/is_valid/compare)
|- schemas.py        SkillMeta, SkillPermissions, Skill, SkillMatch, ... (strict)
|- parser.py         SKILL.md split/parse (front-matter + instructions)
|- dependencies.py   resolve_dependencies (tools/skills/python/commands) + unmet
|- registry.py       SkillRegistry (register/get/subset/permitted-tools/describe)
|- selector.py       SkillSelector - deterministic weighted keyword selection
|- loader.py         SkillLoader - discover/load/validate/create/install/update/remove/test
|- __init__.py       public re-exports
```

| Module | Responsibility |
|---|---|
| `parser.py` | `split_front_matter`, `parse_skill_meta`, `parse_skill_md` — reads the `SKILL.md` format. |
| `schemas.py` | `SkillMeta`, `SkillPermissions` (tools/filesystem/network + `effective_tools`), `Skill`, `SkillSummary`, `SkillMatch`, `SkillDependency`/`DependencyKind`, `SkillValidation`, `SkillCheck`, `SkillTestReport`. |
| `versioning.py` | `parse_version`, `is_valid_version`, `compare_versions` (SemVer 2.0.0). |
| `dependencies.py` | `resolve_dependencies(skill, tool_names, skill_ids, ...)` and `unmet(dependencies)` for tools / skills / python packages / external commands. |
| `registry.py` | `SkillRegistry`: register/unregister/lookup, `summaries`, `subset`, `permitted_tools(ids)`, `describe(ids)`. |
| `selector.py` | `SkillSelector`: `tokenize` + weighted scoring (`select(query, limit, min_score, allowed_ids)`) — **no model call**, so results are reproducible/testable. |
| `loader.py` | `SkillLoader`: recursive `discover()`, `load`, `validate`, `create`, `install`, `update`, `remove`, `test`, and a gated `load_provided_tools` (off by default). |
| `errors.py` | `SkillError` (+ `SkillValidationError`, `SkillNotFoundError`, `SkillInstallError`, `SkillDependencyError`). |

### Agent integration (implemented)

```
Agent._execute  step 0
  -> SkillSelector.select(message)             # deterministic matches
  -> Agent._apply_skills(matches)
        - scoped_registry = global tools  ∩  union(skill.permitted_tools)
        - when allow_skill_code: load each skill's tools.py (gated)
        - build system prompt: "ONLY call these tools" + "## Skill: <name>" instructions
  -> executor runs against scoped_registry only
  -> emits AgentEvent(type="skills") + "warning" events
  -> AgentResult.skills = matches
```

**Skills can only RESTRICT the tool set, never expand it**: the scoped registry
is the intersection of the global registry with the selected skills' permitted
tools, and the global `PermissionPolicy` is unchanged. Skill instructions are
added to the system prompt below the policy block and cannot override it.

### Backend integration

`app/backend/nexus_backend/routers/skills.py` exposes the skills engine over
HTTP. `main.py` builds the `SkillLoader` (root = `workspace.root / "skills"`),
discovers skills at startup and passes them to the `Agent`; mutations call
`agent.reload_skills()`.

| Route | Purpose |
|---|---|
| `GET /api/skills` | List installed skills (summary + validation + dependencies). |
| `GET /api/skills/select` | Deterministic skill selection for a query (`limit`, `min_score`). |
| `GET /api/skills/{id}` | Skill detail (adds instructions/permissions/examples). |
| `POST /api/skills/{id}/test` | Run the skill self-test → `SkillTestReport`. |
| `POST /api/skills` | Create a new skill (requires `confirm=true`). |
| `POST /api/skills/install` | Install a skill (requires `confirm=true`). |
| `POST /api/skills/{id}/update` | Update a skill (requires `confirm=true`). |
| `DELETE /api/skills/{id}` | Remove a skill (requires `confirm=true`). |

### Phase 4 decisions

- **Declarative, not code.** A skill is a folder; the core interprets
  `SKILL.md`. Provided `tools.py` code is loaded **only** when
  `NEXUS_SKILLS_ALLOW_CODE` is enabled (default off).
- **Deterministic selection.** Selection is a weighted keyword/tag score, so it
  is reproducible and unit-testable without an LLM.
- **Least privilege by construction.** Skills restrict the executable tool
  surface, and the global permission policy always wins.
- **Recursive discovery.** Skills may live in nested categorised folders
  (e.g. `skills/custom-skills/text-tools`); `discover()`/`_locate()` search the
  whole tree with a path-escape guard.

---

## 10. Tool Execution & Permission System Module Map (Phase 5)

Phase 5 turns the tool abstraction into a **controlled execution pipeline** and
makes Nexus approval-based: every tool call is validated, risk-assessed,
permission-checked, possibly held for explicit approval, run under time/output
limits in isolation, and audited. Three new `core/` packages plus a larger tool
set implement this; all remain framework-agnostic.

```
core/permissions/
|- base.py        PermissionLevel, Decision, PermissionRequest, PermissionDecision
|- risk.py        RiskAssessment (safe / at_risk) - "can this call harm the user?"
|- policy.py      PermissionPolicy, DefaultPolicy, GuardedPolicy, ReadOnlyPolicy,
|                 AllowAllPolicy, DenyAllPolicy
|- approvals.py   ApprovalRecord/Decision/Status, ApprovalHistory (Protocol),
|                 ApprovalBroker (+ redact_arguments)
|- manager.py     PermissionManager (mode + policy + broker), PolicyPermissions
|- __init__.py    public re-exports

core/execution/
|- limits.py      RunnerLimits (tool/command/python/browser/desktop timeouts,
|                 max_output_bytes, max_processes, tool_retries, approval_timeout)
|- processes.py   ProcessKind, ProcessStatus, TrackedProcess, ProcessRegistry
|- engine.py      ExecutionEngine (run_command/run_python/spawn_worker) -> CommandResult
|- workers.py     PersistentWorker (newline-JSON worker protocol, auto-restart)
|- runner.py      ToolRunner.run_call -> ToolCallOutcome (the single pipeline)
|- runtime.py     ToolRuntime bundle (engine, processes, browser, desktop, media, images, automation, documents, memory)
|- audit.py       AuditEntry, AuditLog (bounded in-memory, arguments redacted)

core/tools/
|- validation.py  JSON-schema-subset validate_arguments + validate_result
|- paths.py       resolve_within (workspace containment guard)
|- files.py       write_file/edit_file/make_dir/move_path/delete_file/delete_dir
|- exec.py        run_command/run_python/list_processes/kill_process
|- automation.py  8 browser/desktop tools (worker-backed, Phase 8)
|- media.py       26 media tools (Phase 6)
|- images.py      18 image tools (Phase 7)
|- documents.py   12 document/productivity tools (Phase 9)
|- memory.py      20 memory/project-intelligence tools (Phase 10)
|- autonomy.py    24 autonomous-agent tools (Phase 13)
|- registry.py    + categories/by_category/search/describe_grouped
|- __init__.py    + build_registry() (full Phase 5-13 set, 122 tools)
```

| Module | Responsibility |
|---|---|
| `permissions/base.py` | `PermissionLevel` (SAFE 0 → CRITICAL 4), `Decision`, `PermissionRequest`/`PermissionDecision` with `allowed`/`denied`/`needs_approval`. |
| `permissions/risk.py` | `RiskAssessment.safe()` / `.at_risk(reason)` — per-call risk signal produced by `Tool.assess_risk`. |
| `permissions/policy.py` | `GuardedPolicy` (default: auto-approve non-risky, hold risky), `DefaultPolicy` (threshold), `ReadOnlyPolicy`, `AllowAllPolicy`, `DenyAllPolicy`. |
| `permissions/approvals.py` | `ApprovalBroker`: create request → emit event → wait for decision/timeout (fail-safe deny) → persist; `redact_arguments` masks secret-looking keys. |
| `permissions/manager.py` | `PermissionManager`: mode (`guard`/`auto`/`read_only`/`ask`/`deny`) + threshold + allow/deny lists, rebuilds the policy on change; `PolicyPermissions` adapts a bare policy. |
| `execution/engine.py` | Spawns isolated subprocesses with bounded output capture and per-call timeouts; kills on timeout/cancel. |
| `execution/processes.py` | `ProcessRegistry`: tracks/finishes/terminates worker processes, `terminate_run(run_id)`, bounded history. |
| `execution/workers.py` | `PersistentWorker`: long-lived JSON-line worker for browser/desktop, restarts on failure. |
| `execution/runner.py` | `ToolRunner.run_call`: registry lookup → validate → risk → policy → approval → `_run_tool` (timeout/retry/validate_result) → audit. |
| `execution/audit.py` | Bounded in-memory audit log of every call (arguments redacted). |
| `tools/validation.py` | Dependency-free JSON-schema subset (types, required, enum, bounds, pattern, items, defaults, `additionalProperties`); result envelope validation/truncation. |
| `tools/paths.py` | `resolve_within` — refuses absolute paths and workspace escapes. |

### Execution pipeline (implemented)

```
ToolRunner.run_call(name, args)
  -> registry.get(name)                         (else ToolNotFound -> unknown-tool observation)
  -> validate_arguments(tool.parameters, args)  (else ToolValidationError)
  -> risk  = tool.assess_risk(args, ctx)
  -> decision = permissions.policy.evaluate(PermissionRequest(..., risky, risk_reason))
        DENY            -> audit, emit "tool_denied", return denied outcome
        REQUIRE_APPROVAL-> interactive? ApprovalBroker.request(...) : report "require_approval"
                                (broker waits for POST /permissions/approvals/{id} or times out -> denied)
        ALLOW           -> proceed
  -> _run_tool: asyncio.wait_for(tool.timed_run, tool_timeout) with bounded retries
        -> validate_result (envelope shape + output truncation)
  -> audit.record(AuditEntry(arguments redacted))
```

`ToolRunner` is the **single** path used by both the agent's executor and the
direct `POST /api/tools/{name}/run` endpoint, so validation, permissions,
approvals and auditing cannot be bypassed.

### Backend integration

`app/backend/nexus_backend/main.py` builds the `ToolRuntime` (engine + process
registry + the optional browser/desktop, media, image and document studios), a
`PermissionManager` (mode from
settings) with an `ApprovalBroker` backed by `SqliteApprovalHistory`, an
`AuditLog`, the full `build_registry()`, and one `ToolRunner(interactive=True)`;
all are exposed on `app.state` and the runtime is shut down on exit.

| Route | Purpose |
|---|---|
| `GET /api/permissions` | Active mode, threshold, allow/deny lists and policy description. |
| `PUT /api/permissions` | Change mode / threshold / allow-deny lists at runtime. |
| `GET /api/permissions/approvals` | Pending approval requests. |
| `GET /api/permissions/approvals/history` | Recent approval records (persisted in SQLite). |
| `POST /api/permissions/approvals/{id}` | Approve or deny a pending request (unblocks a waiting run). |
| `GET /api/permissions/audit` | Recent tool executions (arguments redacted). |
| `GET /api/tools` | Tool catalogue (category + search filters). |
| `GET /api/tools/categories` | Category → tool-name map. |
| `POST /api/tools/{name}/run` | Execute one tool call through the controlled pipeline. |

### Phase 5 decisions

- **Guard mode is the default.** Nexus acts freely on safe operations and stops
  only when a call can genuinely put the user at risk (destructive file ops,
  shell/Python execution, desktop control, external uploads). Matches the user
  instruction *"ask to approve only if the permission can put me in risk"*.
- **One pipeline.** The agent executor and the direct tools API share a single
  `ToolRunner`, so there is exactly one place where safety is enforced.
- **Least privilege by path.** Filesystem tools resolve every target through
  `resolve_within`, so nothing can read/write/delete outside the workspace.
- **Fail-safe approvals.** An approval that is not answered within the timeout
  **expires and denies** the call; secrets in arguments are redacted both in the
  approval record and in the audit log.
- **Isolation & limits.** Machine-touching tools run in isolated subprocesses
  with per-call timeouts, bounded captured output and a tracked process cap;
  a long-lived worker (Playwright/PyAutoGUI) is used for browser/desktop.

---

## 11. Video & Media Studio Module Map (Phase 6)

A local, FFmpeg-based media engine. Everything runs through the same Phase 5
controlled pipeline — media tools are ordinary tools with a `media` category.

```
core/media/
  studio.py       MediaStudio.create()  - the single façade shared by all tools
  ffmpeg.py       FFmpegClient          - argv-list invocation, -progress, escaping
  probe.py        inspect via ffprobe   - streams / duration / format / kind
  operations.py   MediaEditor           - trim/merge/crop/resize/aspect/audio/compress/thumbnail/transition
  render.py       RenderManager         - background jobs + live progress + cancel
  assemble.py     VideoAssembler        - storyboard -> rendered short
  assets.py       AssetManager          - title-card / stick-figure / ComfyUI (optional)
  tts.py          TTSManager            - EdgeTTSProvider (online neural voices)
  subtitles.py                          - SRT/VTT generate + burn-in / soft-mux
  storyboard.py                         - storyboard planning
  capabilities.py 11 capability presets
  profiles.py     8 export profiles     - youtube_shorts, tiktok, preview_480p, ...
```

`core/tools/media.py` exposes **26 tools** (`MEDIA_TOOLS`): read-only status ones
are `SAFE`; re-encoding/write operations are `MODERATE`; `assemble_video` has a
larger `run_timeout`. `app/backend/nexus_backend/main.py` builds the studio once
at startup (when `NEXUS_MEDIA_ENABLED` is true), shares it via the tool runtime,
and **unregisters the media tools entirely when the studio is disabled**.

### Backend integration

- `routers/media.py` (read-only): `GET /api/media/status`, `/profiles`,
  `/capabilities`, `POST /api/media/inspect`, `GET /api/media/renders`,
  `/renders/{job_id}`, `POST /renders/{job_id}/cancel`.
- All edits/renders/creation run through `POST /api/tools/{name}/run`, so they
  are subject to risk assessment, approvals and the audit log.

### Phase 6 decisions

- **No shell strings, ever.** FFmpeg is always invoked with an explicit argument
  list, so user-supplied paths/text can never be interpreted by a shell.
- **Sources are immutable.** Operations write to new outputs; the source file is
  never overwritten and every path is workspace-contained.
- **Optional providers degrade gracefully.** ComfyUI is used only when
  `NEXUS_COMFYUI_URL` is set; edge-tts reports itself unavailable offline. Missing
  optional capabilities never disable local editing.
- **Completion is verifiable.** A render is only "done" once the output file
  exists on disk and `ffprobe` can read it back (duration / codec / size).

---

## 12. Image Generation & Editing Studio Module Map (Phase 7)

A local, Pillow-based image engine with an optional OpenCV/Numpy bridge.
Everything runs through the same Phase 5 controlled pipeline — image tools are
ordinary tools with an `image` category.

```
core/images/
  studio.py       ImageStudio.create()   - the single façade shared by all tools
  engine.py       ImageEngine            - load/save, format sniffing, inspect, Numpy/OpenCV bridge
  operations.py   ImageEditor            - resize/crop/rotate/flip/convert/enhance/thumbnail
  background.py                          - chroma-key + OpenCV grabCut background removal
  providers.py    ImageProviderManager   - local-canvas (offline) / comfyui (HTTP, optional)
  generation.py   ImageGenerator         - prompt -> image, batch, variations, inpaint, outpaint
  profiles.py     15 export profiles     - youtube_thumbnail (1280x720 JPEG cover), ...
  capabilities.py 10 capability presets
  schemas.py, errors.py
```

`core/tools/images.py` exposes **18 tools** (`IMAGE_TOOLS`): read-only status
ones are `SAFE`; re-encoding/generation/write operations are `MODERATE`; batch
generation has a larger `run_timeout` (900 s). `app/backend/nexus_backend/main.py`
builds the studio once at startup (when `NEXUS_IMAGE_ENABLED` is true), shares it
via the tool runtime, and **unregisters the image tools entirely when the studio
is disabled**.

### Backend integration

- `routers/images.py` (read-only): `GET /api/images/status`, `/profiles`,
  `/capabilities`, `POST /api/images/inspect`.
- All edits/generation run through `POST /api/tools/{name}/run`, so they are
  subject to risk assessment, approvals and the audit log.

### Phase 7 decisions

- **Pillow is the core, OpenCV is optional.** Every basic operation works with
  Pillow + Numpy alone; grabCut background removal, inpainting and outpainting
  report themselves unavailable when `opencv-python-headless` is missing.
- **Offline provider by default.** `local-canvas` generates procedural images
  with no model download and no network; `comfyui` is used only when
  `NEXUS_IMAGE_GENERATION_URL` is set and otherwise reports why it is disabled.
- **Workspace-contained outputs.** Every input/output path resolves through the
  same containment guard, and outputs land under `outputs/images/`.
- **Named, reproducible exports.** Export profiles and capability presets are
  data, so a given request always produces the same format/size/quality.

---

## 13. Browser & Desktop Automation Module Map (Phase 8)

A safety-first automation layer over two long-lived workers (Playwright/Chromium
for the browser, PyAutoGUI for the desktop). Everything runs through the same
Phase 5 controlled pipeline — automation tools are ordinary tools with an
`automation`/`browser`/`desktop` category — and every call passes through the
`core.automation` facades, which refuse forbidden actions, classify risk and
record a redacted audit trail.

```
core/automation/
  studio.py       AutomationStudio.create()  - the single façade shared by all tools
  facade.py       AutomationFacade.perform   - classify -> refuse -> dispatch -> record
  browser.py      BrowserFacade              - 26-action browser vocabulary
  desktop.py      DesktopFacade              - 16-action desktop vocabulary
  safety.py       classify_browser/desktop   - risk + reason + sensitive label; redact_params
  actions.py      BROWSER_ACTIONS (26), DESKTOP_ACTIONS (16), FORBIDDEN_ACTIONS (7)
  log.py          AutomationLog              - bounded, redacted ring buffer
  schemas.py, errors.py

tools/workers/
  browser_worker.py   BrowserSession   - Playwright/Chromium actions
  desktop_worker.py   DesktopSession   - PyAutoGUI actions
```

`core/tools/automation.py` exposes **8 tools** (`AUTOMATION_TOOLS`): read-only
`automation_status` / `browser_read` are `SAFE`; `browser_capture` /
`desktop_screen` are `MODERATE`; the mutating `browser_session`,
`browser_navigate`, `browser_interact` and `desktop_control` are `HIGH` and held
for approval. Each tool refines its risk per action via `assess_risk`.
`app/backend/nexus_backend/main.py` builds the studio once at startup (when
`NEXUS_AUTOMATION_ENABLED` is true), shares it via the tool runtime, and
**unregisters the 8 automation tools entirely when the studio is disabled**.

### Backend integration

- `routers/automation.py` (read-only): `GET /api/automation/status`, `/actions`,
  `/history`, `/classify`.
- All actions run through `POST /api/tools/{name}/run`, so they are subject to
  risk assessment, approvals and the audit log.

### Phase 8 decisions

- **Safety is a first-class layer, not a check.** The action vocabulary, the
  forbidden set and the sensitive-action labels live in `core/automation` and are
  shared by the tools and the workers, so a new action cannot silently bypass
  classification.
- **Forbidden actions are refused outright.** CAPTCHA solving/bypass, auth
  bypass, credential theft/reading/injection and cookie export are permanently
  denied — the approval flow cannot authorise them.
- **Sensitive by default.** Navigation, clicking, form input/submission,
  downloads and all desktop control are treated as acting on the user's behalf
  and are held for approval; payment/auth-flow URLs are flagged explicitly.
- **Nothing secret reaches the model.** Worker responses null out password
  values, and the audit log redacts password/token/secret keys recursively.
- **Workers stay persistent and restartable.** Browser/desktop state lives in
  long-lived `PersistentWorker` processes that the `ProcessRegistry` tracks and
  restarts on failure, so a crashed Chromium does not take down the agent.

---

## 14. Document & Productivity Studio Module Map (Phase 9)

A local document-generation and productivity engine. It creates, reads, converts,
previews and verifies professional files across seven formats (PDF, DOCX, XLSX,
PPTX, CSV, TXT, Markdown) with no network dependency. Every write path is
verified before success is reported, and all outputs land under
`outputs/documents/` or `outputs/presentations/` through the Phase 5 controlled
pipeline — document tools are ordinary tools with a `document` category.

```
core/documents/
  studio.py      DocumentStudio.create()  - the single façade shared by all tools
  engine.py      DocumentEngine           - create/read/convert/verify orchestration
  schemas.py     DocumentFormat, DocumentKind, Block, DocumentContent,
                 SpreadsheetContent, PresentationContent, DocumentInfo,
                 DocumentExtract, ConversionResult, VerificationResult
  formats.py     extension->format map, format->kind grouping, library availability
  markdown.py    parse_markdown -> Block[], blocks_to_markdown/html/text
  readers.py     inspect_document / read_document (docx, pdf, xlsx, pptx, csv, txt, md)
  writers.py     write_docx / write_pdf / write_text / write_xlsx / write_csv / write_pptx
  templates.py   13 named scaffolds (6 documents, 4 spreadsheets, 3 presentations)
  summarize.py   offline extractive summary
  convert.py     convert_document (same-family only)
  preview.py     preview_document (text + optional HTML)
  verify.py      verify_document / ensure_verified
  errors.py
```

`core/tools/documents.py` exposes **12 tools** (`DOCUMENT_TOOLS`): read-only
`document_status`, `list_document_templates`, `inspect_document`,
`read_document`, `summarize_document` and `verify_document` are `SAFE`; the
mutating `preview_document`, `create_document`, `create_spreadsheet`,
`create_presentation`, `convert_document` and `export_markdown` are `MODERATE`.
Each creation/conversion/export verifies its output before reporting success.
`app/backend/nexus_backend/main.py` builds the studio once at startup (when
`NEXUS_DOCUMENT_ENABLED` is true), shares it via the tool runtime, and
**unregisters the 12 document tools entirely when the studio is disabled**.

### Backend integration

- `routers/documents.py` (read-only): `GET /api/documents/status`, `/templates`,
  `POST /api/documents/inspect`.
- Creation/conversion/export run through `POST /api/tools/{name}/run`, so they are
  subject to risk assessment, approvals and the audit log.

### Phase 9 decisions

- **Everything is verified, not assumed.** Create/convert/export round-trip the
  written file through the readers and `verify_document` before returning
  success, so a corrupt output surfaces as an error rather than a silent failure.
- **Formats are data, not code paths.** The extension→format→kind maps and the
  per-format library table drive availability reporting, so a missing optional
  library degrades one format instead of breaking the studio.
- **Templates are declarative.** The 13 scaffolds are structured data, so the
  same request always yields the same layout and section headings.
- **Conversion is deliberately bounded.** Only same-family conversions (e.g.
  pdf/docx/txt/md, xlsx/csv) are allowed; cross-family requests raise
  `DocumentConversionError` instead of producing a lossy or misleading file.
- **Offline by design.** Summarisation and Markdown handling are pure-Python, so
  Phase 9 needs no model or network access.

---

## 15. Memory & Project Intelligence Module Map (Phase 10)

A self-contained persistent-memory subsystem that lets Nexus resume a project
from previously stored context instead of asking the user to repeat everything.
It keeps its **own** SQLite database (`database/memory.sqlite3`) and its own
SQLAlchemy `MemoryBase`, separate from the application store, so memory can be
enabled, disabled or reset independently. Retrieval is offline and deterministic
(keyword or vector) and adds **no new dependencies** (stdlib + SQLAlchemy +
Pydantic). Memory tools are ordinary tools with a `memory` category and run
through the Phase 5 controlled pipeline.

```
core/memory/
  studio.py      MemoryStudio.create()  - the single façade shared by all tools
  engine.py      MemoryEngine           - remember/recall + project/preference/
                 config/task/skill-usage/conversation + build_context()
  store.py       MemoryBase, ORM rows, MemoryStore protocol, SqliteStore
                 (database/memory.sqlite3, WAL + foreign keys), counts()
  retrieval.py   tokenize/keyword_score, HashingEmbedder + cosine, select_relevant
  schemas.py     MemoryKind, Role, ConversationTurn, ProjectRecord,
                 PreferenceRecord, TaskRecord, SkillUsageRecord, ConfigRecord,
                 MemoryEntry, MemoryHit, MemoryQuery, ProjectContext
  errors.py
```

`core/tools/memory.py` exposes **20 tools** (`MEMORY_TOOLS`): the read-only
`memory_status`, `list_projects`, `get_project`, `recall_memory`,
`build_project_context`, `list_preferences`, `list_tasks`, `list_skill_usage`,
`list_config` and `get_conversation` are `SAFE`; the mutating `remember`,
`update_memory`, `forget_memory`, `upsert_project`, `delete_project`,
`set_preference`, `set_config`, `record_task`, `record_skill_usage` and
`record_conversation_turn` are `MODERATE`. `app/backend/nexus_backend/main.py`
builds the studio once at startup (when `NEXUS_MEMORY_ENABLED` is true), shares
it via the tool runtime, and **unregisters the 20 memory tools entirely when the
studio is disabled**.

### Backend integration

- `routers/memory.py` (read-only): `GET /api/memory/status`, `/projects`,
  `/projects/{name}`, `/preferences`, `/tasks`, `/skills`, `/config`,
  `/conversation`, `POST /api/memory/recall`, `POST /api/memory/context`.
- Writes run through `POST /api/tools/{name}/run`, so they are subject to risk
  assessment, approvals and the audit log.

### Phase 10 decisions

- **A separate datastore.** Memory uses its own `MemoryBase` and
  `database/memory.sqlite3`, so the memory schema can evolve and be reset without
  touching the application database.
- **Offline, deterministic retrieval.** `keyword` scoring (query-token coverage
  plus a tag bonus) and a deterministic `HashingEmbedder` bag-of-words `vector`
  mode need no model or network, which satisfies "resume a project" without a
  provider dependency.
- **Boosts break ties, they do not create matches.** Importance and recency only
  adjust entries that already matched, so an unrelated memory can never cross the
  relevance threshold.
- **Partial updates merge.** `upsert_project` overwrites only the fields the
  caller passes, preserving everything else on the existing record.
- **Context is assembled, not dumped.** `build_project_context` renders a single
  bounded prompt string (project, relevant memories, recent tasks, preferences,
  configuration, recent conversation) capped by `max_context`.

---

## 16. Desktop Interface Module Map (Phase 11)

The desktop application is a **three-tier** stack: a **Tauri v2 (Rust) shell**
hosting a **React/TypeScript UI**, talking to the existing **FastAPI backend**
over HTTP/SSE. The shell adds no business logic - it only packages the web UI as
a native Windows window - so all state and behaviour stay in the backend, which
already serves every screen.

```
app/frontend/
  index.html, package.json, vite.config.ts       Vite 6 + React 18 + TS 5.6 (strict)
  tsconfig.json, tsconfig.node.json              project-reference build (tsc -b)
  src/
    main.tsx, App.tsx                            entry + router
    lib/types.ts                                 TS mirrors of every backend schema
    lib/api.ts                                   typed client: ApiError, nexus.* ,
                                                 streamSSE, fileUrl(), nexus.apiBase
    styles/theme.css, styles/global.css          design tokens (dark default + light)
    components/ui.tsx                            Button, Card, Field, TextInput,
                                                 TextArea, Select, Switch, Badge,
                                                 Chip, Stat, Spinner, EmptyState,
                                                 JsonView, Tabs, Modal, Toast, useAsync
    components/layout/Sidebar.tsx, AppShell.tsx  grouped nav + topbar (health/approval
                                                 badges, theme toggle)
    components/ApprovalDialog.tsx                global approval modal
    components/ToolRunner.tsx                     reusable JSON tool-invocation panel
    state/ThemeContext.tsx                        theme -> localStorage nexus.theme
    state/ApprovalContext.tsx                     polls /api/permissions/approvals
    screens/                                     Chat, Tasks, Providers, Logs,
                                                 MediaStudio, ImageStudio, Documents,
                                                 Gallery, Projects, Skills, Files,
                                                 Settings (12 screens)
  src-tauri/                                     Tauri v2 desktop shell
    Cargo.toml, .cargo/config.toml               MSRV-aware resolution (rustc 1.89)
    build.rs, src/main.rs, src/lib.rs            tauri_build + run()
    tauri.conf.json                              product "Nexus", id com.nexus.desktop,
                                                 dev 1420, dist ../dist
    capabilities/default.json                    window permissions (core:default)
    icons/                                       generated app icons
```

`app/backend/nexus_backend/routers/files.py` backs the File Explorer and Gallery
with read-only workspace access: `GET /api/files/list` (folders-first listing),
`/read` (bounded text preview + truncation) and `/download` (streamed bytes).
Every path is confined to the workspace via `resolve_within`, so the UI cannot
escape the project root.

### Backend integration

- The UI consumes the **existing** API surface unchanged (health, providers,
  chat/stream, agent, tools, permissions/approvals/audit, skills, memory, media,
  images, documents) plus the new read-only `/api/files/*` routes.
- Dev: Vite (port 1420) proxies `/api` to the backend on `127.0.0.1:8765`; the
  default CORS origins include the Vite dev origins and the Tauri webview origin
  (`tauri.localhost`).

### Phase 11 decisions

- **Thin shell, thick backend.** Tauri only hosts the web UI; there is no Rust
  side-channel, so every screen is exercised against the real HTTP API.
- **One typed client.** `lib/api.ts` centralises the base URL
  (`nexus.apiBase`), error handling and SSE parsing, so screens stay declarative.
- **Global approvals.** A single `ApprovalContext` + `ApprovalDialog` surfaces
  risky tool calls from any screen, matching the backend broker's pause/expire
  semantics.
- **MSRV-aware Rust.** The shell pins `rust-version = "1.89"` with
  `[resolver] incompatible-rust-versions = "fallback"` so it builds on the
  machine's existing toolchain (selects Tauri 2.11.x) without a new install.

---

## 17. Testing, Security & Optimization Module Map (Phase 12)

Phase 12 adds a cross-cutting reliability layer rather than a new feature
surface: shared SQLite tuning, HTTP security headers, and a backup/restore
subsystem.

```
core/
  sqlite.py                  apply_pragmas() — one PRAGMA set for every connection
  backup/
    errors.py                BackupError / BackupNotFoundError / BackupValidationError
    manager.py               BackupManager — create/list/inspect/restore/delete/prune

app/backend/nexus_backend/
  security.py                SecurityHeadersMiddleware (defensive response headers)
  routers/backup.py          /api/backup/* routes
```

### Performance & durability: shared SQLite tuning

`core/sqlite.apply_pragmas()` is applied to every connection by both the
application database (`database.py`) and the memory store (`core/memory/store.py`):
`foreign_keys=ON`, `journal_mode=WAL`, `synchronous=NORMAL`, `busy_timeout=5000`,
a bounded page cache (`cache_size`) and `temp_store=MEMORY`. The main win is
`busy_timeout`: a competing writer now waits for the lock instead of failing
immediately with "database is locked".

### Security hardening

`SecurityHeadersMiddleware` attaches, with `setdefault` (so a handler may
override), `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
`Referrer-Policy: no-referrer`, a strict `Content-Security-Policy`
(`default-src 'none'`), `Cross-Origin-Opener-Policy: same-origin`, a
`Permissions-Policy` denying geolocation/microphone/camera/USB, and
`X-Permitted-Cross-Domain-Policies: none`. `Cross-Origin-Resource-Policy` is
deliberately omitted so the cross-origin dev/Tauri previews keep working. The
Tauri shell's `tauri.conf.json` sets a restrictive production CSP (`script-src
'self'`) plus a `devCsp` that also allows the Vite HMR websocket and the
React-refresh inline preamble. Secrets continue to be redacted from logs
(`logger.RedactionFilter`) and from persisted approval arguments
(`redact_arguments`).

### Backup & restore

`BackupManager` captures the *durable state* — the application database, the
memory database and the non-secret `config/` directory — into a timestamped,
checksummed `*.nexusbackup.zip` under `<root>/backups`:

```
backups/<UTC timestamp>[-label].nexusbackup.zip
  manifest.json                     version, app_version, schema_version, files[]
  payload/                          database/nexus.sqlite3, database/memory.sqlite3, config/...
```

- Databases are snapshotted with SQLite's **online backup API**, so the copy is
  consistent even while the app holds the DB open in WAL mode.
- A restore **verifies every file's SHA-256** against the manifest before
  overwriting, takes an automatic **`pre-restore` safety archive** first, and
  reports `restart_required` (open handles are not swapped in-process).
- Archives are pruned to `NEXUS_BACKUP_MAX_ARCHIVES` (default 20).

Route surface (`routers/backup.py`): `GET /api/backup/status`,
`GET /api/backup`, `POST /api/backup`, `GET /api/backup/{name}`,
`POST /api/backup/{name}/restore?confirm=true`,
`DELETE /api/backup/{name}?confirm=true`. Restore/delete require an explicit
`confirm`; a disabled subsystem returns HTTP 503.

### Phase 12 decisions

- **State, not artifacts.** Backups capture databases + config only — not the
  potentially huge `outputs/` media trees — keeping archives small and fast.
- **Verify before overwrite.** Manifest checksums gate every restore, and a
  safety archive makes even a mistaken restore recoverable.
- **`setdefault` headers.** Security headers never clobber a handler's own
  values, and touch headers only (no measurable per-response cost).

---

## 18. Advanced Autonomous Agent Module Map (Phase 13)

Phase 13 turns the single agent into a small **agent team**: a coordinator
decomposes a request into role-specific delegations, runs each specialist
through the existing agent brain, shares findings on a message bus, and applies
a quality check before returning a verified result. On top of that sit reusable
workflows, background jobs, a scheduler, automatic diagnosis/repair, a skill
marketplace and an optional plugin/remote surface — all exposed through the
Phase 5 `ToolRunner` and an `/api/autonomy` HTTP API.

```
core/autonomy/
  bus.py            MessageBus — thread-safe, bounded agent-to-agent bus
  schemas.py        AgentRole, Delegation, SpecialistResult, CoordinationResult,
                    AgentMessage, JobStatus/JobRecord, Workflow{Step,Definition,Run},
                    ScheduleEntry, Diagnosis, RepairAttempt/Report, PluginInfo,
                    MarketplaceEntry, RemoteStatus
  specialists.py    SpecialistRegistry + DEFAULT_SPECIALISTS
                    (general | research | coding | media | quality)
  coordinator.py    AgentCoordinator (plan + coordinate), AgentDispatcher
  workflows.py      WorkflowLibrary (research-report, code-and-test,
                    media-pipeline, full-package) + WorkflowRunner
  jobs.py           JobManager + atomic-JSON JobStore
  scheduler.py      WorkflowScheduler + ScheduleStore
  diagnostics.py    Diagnoser (pattern categories) + RepairCycle
  marketplace.py    SkillMarketplace (catalog/search/install/remove)
  plugins.py        PluginLoader (discover + opt-in load)
  remote.py         RemoteAccess gate (off by default, loopback-only)
  studio.py         AutonomyStudio facade (owned by the app)

core/tools/autonomy.py                     AUTONOMY_TOOLS (24 tools)
app/backend/nexus_backend/routers/autonomy.py   /api/autonomy/* routes (26)
app/frontend/src/screens/AutonomyScreen.tsx     eight-tab desktop screen
```

```
                 AutonomyStudio (facade)
                        │
        ┌───────────────┼────────────────┐
   AgentCoordinator  WorkflowRunner    WorkflowScheduler
        │                │                  │
   AgentDispatcher ──────┴─────────► JobManager ──► JobStore (JSON)
   (one Agent/role)                        ▲
        │                                  │
   MessageBus ◄── specialists ─────────────┘
        │
   Diagnoser / RepairCycle · SkillMarketplace · PluginLoader · RemoteAccess
```

### Coordination flow

`AutonomyStudio.plan()` previews the delegations (heuristic role detection over
keyword sets + clause splitting, capped by `max_delegations`).
`AutonomyStudio.coordinate()` runs them through `AgentDispatcher` — each role
gets its own `Agent` built on the shared base brain — publishes each specialist
result on the `MessageBus`, then a `QualityChecker` (default: non-empty verified
output from every delegate) decides the aggregate `status`/`completed` flags.

### Execution & API

- **Tools.** `core/tools/autonomy.py` exposes **24 tools** (12 SAFE, 9 MODERATE,
  3 HIGH) so the agent itself can plan, coordinate, run/submit workflows, manage
  jobs/schedules, diagnose errors, and drive the marketplace/plugins. Every call
  passes through the Phase 5 pipeline (validate → risk → policy → approval →
  execute → audit); the studio is reached via
  `context.metadata["runtime"].autonomy`.
- **HTTP.** `routers/autonomy.py` mirrors the same surface under `/api/autonomy`
  (status, specialists, plan, coordinate, workflows, jobs, schedules, diagnose,
  marketplace, plugins, remote) for the desktop UI; destructive uninstalls
  require `?confirm=true`, and a disabled subsystem returns HTTP 503.
- **Background work.** `JobManager.submit()` schedules an asyncio task that
  reports progress and records a `JobRecord`; the `WorkflowScheduler` ticks on
  `NEXUS_WORKFLOW_TICK_SECONDS` and submits due workflows as jobs. Both stores
  persist as atomic JSON (`jobs_path` / `schedules_path`).

### Phase 13 decisions

- **Reuse the brain.** Specialist agents are ordinary `Agent` instances with a
  role prompt — no parallel execution engine — so permissions, approvals and
  auditing apply unchanged.
- **Heuristic-first planning.** Role detection is deterministic (no model call),
  keeping coordination cheap; a model-driven planner can layer on later.
- **Opt-in risk surface.** The plugin ecosystem (`NEXUS_PLUGINS_ENABLED`) and
  remote access (`NEXUS_REMOTE_ACCESS_ENABLED`) are **off by default**; plugins
  never execute unless explicitly enabled, and remote access is loopback-only
  with an optional token.

---

## 19. Phase Status

See [Nexus-Progress.md](./Nexus-Progress.md) for the live tracker.
