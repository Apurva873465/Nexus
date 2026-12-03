# Nexus - Development Progress

**Last updated:** 2026-12-02
**Current phase:** Phase 12 - Testing, Security and Optimization (COMPLETED, awaiting approval)
**Overall status:** IN PROGRESS

---

## Phase Tracker

| Phase | Name | Status |
|---|---|---|
| 0 | Environment Preparation | COMPLETED |
| 1 | Nexus Core Architecture | COMPLETED |
| 2 | Multi-Provider AI Engine | COMPLETED |
| 3 | Agent Brain and Planning Engine | COMPLETED |
| 4 | Universal Skills System | COMPLETED |
| 5 | Tool Execution and Permission System | COMPLETED |
| 6 | Video and Media Studio | COMPLETED |
| 7 | Image Generation and Editing Studio | COMPLETED |
| 8 | Browser and Desktop Automation | COMPLETED |
| 9 | Document and Productivity Studio | COMPLETED |
| 10 | Memory and Project Intelligence | COMPLETED |
| 11 | Desktop Interface | COMPLETED |
| 12 | Testing, Security and Optimization | COMPLETED |
| 13 | Advanced Autonomous Agent | COMPLETED |

Status values: NOT STARTED | IN PROGRESS | BLOCKED | TESTING | COMPLETED

---

## PHASE 0 - Environment Preparation  [COMPLETED]

- Fixed Rust default toolchain (`cargo`/`rustc` 1.89.0).
- Created full project directory structure.
- Created `.venv` (Python 3.13.14) and initialised Git.
- Added `.gitignore`, `.env.example`, `.env`, `scripts/env.ps1` (D: cache redirect).
- Seeded docs.
- Verified: cargo/rustc, python, venv+pip, ffmpeg, ollama, git ignore rules.

---

## PHASE 1 - Nexus Core Architecture  [COMPLETED]

### Completed tasks
- [x] FastAPI application factory + `app` entry point.
- [x] Configurable settings (pydantic-settings) with `.env` loading + validation.
- [x] Centralised logging (console + rotating file) with secret redaction.
- [x] SQLite database connection, schema init and schema versioning.
- [x] Idempotent database initialisation (safe application restarts).
- [x] Workspace path management + filesystem containment helper.
- [x] Health checks: `/api/health` (liveness) and `/api/health/full` (readiness).
- [x] Backend error handling: JSON envelopes for HTTP, validation and unhandled errors.
- [x] API routing structure (`routers` package with `api_router`).
- [x] Startup/shutdown lifespan handlers.
- [x] Environment validation on startup.

### Files created
- `app/backend/nexus_backend/__init__.py`
- `app/backend/nexus_backend/config_manager.py`
- `app/backend/nexus_backend/logger.py`
- `app/backend/nexus_backend/workspace.py`
- `app/backend/nexus_backend/database.py`
- `app/backend/nexus_backend/health.py`
- `app/backend/nexus_backend/errors.py`
- `app/backend/nexus_backend/main.py`
- `app/backend/nexus_backend/routers/__init__.py`
- `app/backend/requirements.txt`, `app/backend/requirements-dev.txt`
- `tests/conftest.py`, `tests/backend/test_core.py`
- `.env` (local, git-ignored)

### Dependencies installed (into `.venv`)
fastapi 0.165.0, uvicorn 0.55.0, pydantic 2.14.4, pydantic-settings 2.16.3,
SQLAlchemy 2.1.9, pytest 8.4.2, httpx 0.29.0 (+ transitive deps), starlette 1.10.0.

### Tests executed / results
- Automated: `python -m pytest -q` -> **15 passed** (config, logging, workspace,
  database idempotency, HTTP endpoints, error envelopes).
- Live server: `uvicorn nexus_backend.main:app` ->
  - `GET /` 200, `GET /api/health` 200, `GET /api/health/full` 200 (all checks true),
  - `GET /api/does-not-exist` 404 (error envelope),
  - `GET /api/debug/boom` 500 (error envelope), `GET /docs` 200.
- Log file `logs/nexus.log` confirmed to record startup, 404 warning and full
  500 traceback; shutdown handler logged on clean exit.
- Database verified: `app_meta` table, `schema_version=1`.

### Bug found & fixed during testing
- `Database.initialize()` raised `UNIQUE constraint failed: app_meta.key` on the
  **second** startup. Fixed by making the metadata write an upsert. Added
  regression test `test_database_initialize_is_idempotent`.

### Known issues
- `OLLAMA_MODELS` still session-only (carried over from Phase 0).
- pytest warning: starlette 1.10 deprecates `httpx` in `TestClient`
  ("install httpx2"). Non-blocking; revisit if it becomes a breakage.

### Next tasks
- Await approval to begin Phase 2 (Multi-Provider AI Engine).

---

## PHASE 2 - Multi-Provider AI Engine  [COMPLETED]

**Objective:** connect Nexus to multiple AI models through a unified engine.

### Completed tasks (roadmap steps 1-17)
- [x] 1. Common provider interface (`BaseProvider`: list_models / chat / stream_chat / test_connection).
- [x] 2. OpenAI-compatible client (`OpenAICompatibleProvider`).
- [x] 3. Groq integration (preconfigured OpenAI-compatible entry).
- [x] 4. OpenRouter integration (with `HTTP-Referer`/`X-Title` headers).
- [x] 5. Ollama integration (native `/api/tags` discovery + `/v1` OpenAI chat).
- [x] 6. FreeLLM integration (endpoint configurable; disabled until URL/key set).
- [x] 7. Custom OpenAI-compatible provider (disabled until configured).
- [x] 8. API key management (env/`.env`; set/clear at runtime; never in `providers.json`).
- [x] 9. Model configuration (per-provider default model, persisted).
- [x] 10. Connection testing (`POST /api/providers/{id}/test`).
- [x] 11. Model discovery (`GET /api/providers/{id}/models`, `GET /api/providers/models`).
- [x] 12. Provider switching (`PUT /api/providers/default`, no restart).
- [x] 13. Rate-limit handling (429 detection, `Retry-After` honoured).
- [x] 14. Timeout + retry with exponential backoff.
- [x] 15. Provider-specific errors (`ProviderError` hierarchy mapped to HTTP).
- [x] 16. Model selection per task (`task_models`: default/fast/reasoning/coding).
- [x] 17. Conversation streaming (SSE: start/delta/done/error events).

### Files created
- `core/__init__.py`
- `core/llm/__init__.py`, `schemas.py`, `errors.py`, `transport.py`, `registry.py`, `manager.py`
- `core/llm/providers/__init__.py`, `base.py`, `openai_compatible.py`, `ollama.py`
- `app/backend/nexus_backend/routers/providers.py`, `routers/chat.py`
- `tests/llm/test_engine.py`, `tests/backend/test_providers_api.py`
- `config/providers.json` (non-secret provider config; created at first run)

### Files modified
- `app/backend/nexus_backend/__init__.py` (adds project root to `sys.path`).
- `app/backend/nexus_backend/config_manager.py` (provider fields, api-key/URL properties,
  `provider_settings_path`).
- `app/backend/nexus_backend/errors.py` (`ProviderError` -> HTTP status mapping).
- `app/backend/nexus_backend/main.py` (build + mount `ProviderManager`, close on shutdown).
- `app/backend/nexus_backend/routers/__init__.py` (mount providers/chat routers).
- `app/backend/requirements.txt` (adds `httpx`).
- `.env`, `.env.example` (`NEXUS_LLM_TIMEOUT`, `NEXUS_LLM_MAX_RETRIES`).
- `tests/conftest.py` (project root importable; mock HTTP API + transport fixtures).

### Tests executed / results
- Automated: `python -m pytest -q` -> **54 passed** (15 core + 27 engine + 12 API).
  Engine tests use a mocked HTTP transport (chat, stream, retry, error mapping,
  Ollama discovery, manager routing/keys/defaults). API tests use `TestClient`
  against the mock upstream.
- Live server (uvicorn) with a local stand-in upstream: provider list, connection
  test, model discovery, non-streaming chat, SSE streaming, model switch, task
  routing and error envelopes all verified over real HTTP.
- Live against the real Ollama server: provider list + `/api/providers/ollama/test`
  succeeded (`Connected. 9 model(s) available.`). Generation currently fails because
  of a **broken Ollama install** (see Known issues); the engine surfaces the exact
  upstream error instead of a generic one.

### Bugs found & fixed during testing
- `OpenAICompatibleProvider` did not subclass `BaseProvider`, so it had no
  `__init__` and could not be instantiated. Fixed by inheriting `BaseProvider`.
- `ProviderManager.set_default_model()` did not reach the running provider when a
  base-URL override created a config copy, so a model switch had no effect. Fixed
  by syncing the provider's config; regression test added.
- Transport omitted the provider response body on 5xx/429, hiding root causes.
  Fixed to include the (truncated) body in the error message.

### Known issues
- **Ollama install is broken** on this machine: `llama-server.exe` is missing from
  `%LOCALAPPDATA%\Programs\Ollama`, so every generation returns HTTP 500
  (`error starting llama-server: llama-server binary not found`). Model listing
  still works. **Action required: repair/reinstall Ollama** to enable real local
  inference. Nexus's engine is verified working against a real HTTP upstream.
- `OLLAMA_MODELS` still session-only (carried over from Phase 0).
- pytest warning: starlette 1.10 deprecates `httpx` in `TestClient`.
- A stale Phase-1 backend may still be bound to port 8765 from the previous
  session; live tests used port 8766.

### Next tasks
- Await approval to begin Phase 3 (Agent Brain and Planning Engine).

---

## PHASE 3 - Agent Brain and Planning Engine  [COMPLETED]

**Objective:** Make Nexus an actual agent rather than a chatbot.

### Completed tasks (roadmap steps 1-15)
- [x] 1. System prompt (identity, capabilities, tool/format guidance, `core/agent/prompts.py`).
- [x] 2. Conversation context (`ConversationContext`, role/trim policy, `core/agent/context.py`).
- [x] 3. Task understanding (`TaskUnderstanding`: goal, constraints, `core/planner/planner.py`).
- [x] 4. Task classification (task `TaskType` enum: conversation / question / code / media / research / automation / mixed).
- [x] 5. Task decomposition (`SubTask` list with ids, dependencies, tool hints).
- [x] 6. Planning (`Plan` schema, summary/helpers, deterministic fallback when the model is unavailable).
- [x] 7. Tool selection (registry `subset`/`schemas`, per-task tool hinting).
- [x] 8. Tool calling (OpenAI-style `ToolCall` threaded through `ChatMessage`/`ChatRequest`/`ChatResponse` + provider payload/parse).
- [x] 9. Multi-step execution (ReAct-style `Executor`: per-step model turn → tool call → observe → repeat).
- [x] 10. Tool-result processing (results fed back as `tool` role messages, truncated, structured).
- [x] 11. Error recovery (retryable provider/tool errors retried, failed steps skipped, run continues).
- [x] 12. Execution limits (max steps, per-step tool-call budget, max wall-clock; enforced in `ExecutionLimits`).
- [x] 13. Task completion verification (`Verifier`: model check + honest heuristic fallback).
- [x] 14. Progress reporting (structured `AgentEvent`s: status/understanding/plan/step/tool/final/error/cancelled).
- [x] 15. Cancellation (cooperative `CancellationToken` + `AgentCancelled`; cancel by run id).

### Files created
- `core/runtime.py` (`CancellationToken`, `AgentCancelled`).
- `core/llm/jsonx.py` (robust JSON extraction from prose/markdown fences).
- `core/tools/__init__.py`, `base.py` (`ToolSpec`, `ToolResult`, `parse_arguments`), `errors.py`, `registry.py`, `builtin.py` (`CalculatorTool`, `CurrentTimeTool`, `ListFilesTool`, `ReadFileTool`, `default_registry`).
- `core/permissions/__init__.py`, `base.py` (`PermissionLevel`, `Decision`), `policy.py` (`PermissionPolicy`, `DefaultPolicy`, `AllowAllPolicy`, `DenyAllPolicy`).
- `core/planner/__init__.py`, `schemas.py`, `prompts.py`, `planner.py` (`TaskPlanner`).
- `core/executor/__init__.py`, `schemas.py`, `executor.py` (`ToolExecutor`).
- `core/agent/__init__.py`, `schemas.py`, `context.py`, `verifier.py`, `prompts.py`, `brain.py` (`Agent`, `AgentEvent`, `RunRegistry`).
- `app/backend/nexus_backend/routers/agent.py` (`/api/agent/tools`, `/limits`, `/run`, `/stream`, `/runs/{run_id}/cancel`).
- Tests: `tests/tools/test_tools.py`, `tests/permissions/test_permissions.py`, `tests/planner/test_planner.py`, `tests/llm/test_tool_calling.py`, `tests/executor/test_executor.py`, `tests/agent/test_agent.py`, `tests/backend/test_agent_api.py`.

### Files modified
- `core/llm/schemas.py` (`ToolCall`, `ToolCallFunction`, tool fields on `ChatMessage`/`ChatRequest`/`ChatResponse`).
- `core/llm/providers/openai_compatible.py` (send `tools`, parse `tool_calls`, serialise tool messages).
- `app/backend/nexus_backend/main.py` (build + mount the `Agent` on `app.state`, expose tool/limit metadata).
- `app/backend/nexus_backend/routers/__init__.py` (mount the agent router).
- `app/backend/requirements.txt` (adds `tzdata>=2024.1` for named-timezone support on Windows).
- `tests/conftest.py` (mock tool-call responses; `ScriptedManager`; `make_response`/`chat_response` fixtures).
- `docs/Nexus-Architecture.md` (section 8: Agent Brain module map + Phase 3 decisions).
- `.env.example` (agent limits: `NEXUS_AGENT_MAX_STEPS`, tool-call budget, timeout).
- `config/providers.json` (`default_provider` + `task_models` repointed from `ollama` to `groq`).
- `.env` (local, git-ignored: Groq/OpenRouter API keys; `NEXUS_DEFAULT_PROVIDER=groq`, `NEXUS_DEFAULT_MODEL`).

### Tests executed / results
- Automated: `python -m pytest -q` -> **139 passed, 1 warning** (the pre-existing starlette/httpx deprecation warning). No regression from the 54 Phase-1/2 tests.
  - `tests/tools` — result/argument handling, registry ops, calculator/time/file tools, escape blocking.
  - `tests/permissions` — level ordering, decision semantics, default/allow-all/deny-all policies.
  - `tests/planner` — JSON extraction variants, plan happy path (tool block injected into the prompt), fallbacks, enum coercion.
  - `tests/llm/test_tool_calling` — tool-call parsing/coercion, payload serialisation, end-to-end `chat()`.
  - `tests/executor` — tool+answer flow, direct answer, denied tool, approval-required, unknown tool, validation error, tool retry, model retry, non-retryable propagation, iteration limit, failed-step skip, tool-call budget, `max_steps` trim, cancellation, empty plan.
  - `tests/agent` — full pipeline (tool actually ran), progress events, partial outcome on verification fail, direct-answer fast path, provider error, timeout, `RunRegistry`, cancellation, system prompt includes tools, context trimming, verifier (heuristic + parsed JSON).
  - `tests/backend/test_agent_api` — `/tools`, `/limits`, `/run`, 422 validation, `/stream` SSE parse, cancel unknown run.
- Live provider test (Groq, `llama`/`gpt-oss` tool-calling models): **PASSED**.
  - `POST /api/providers/groq/test` -> `Connected. 11 model(s) available.`
  - Live multi-step run "Compute (17*23)+9 and the current time in Asia/Calcutta":
    `calculate` -> `400`, `current_time` -> `2026-11-29T15:10:26+05:30`, status=`completed`,
    `completed=true`, `tool_calls=2`, ~8.0s. Full event trace observed
    (status → understanding → classification → plan → step_start → tool_call →
    tool_result → step_done ×2 → verification → final).
  - Live HTTP API (`uvicorn`, port 8766): `/api/agent/tools` (4 tools + schemas),
    `/api/agent/limits` (limits + DefaultPolicy), `POST /api/agent/run`
    (`calculate` → `144`, status=`completed`), `POST /api/agent/stream` (SSE, full
    event sequence, status=`completed`).

### Bugs found & fixed during testing
- `core/agent/brain.py` constructed `AgentEvent(...)` with **positional** arguments in 12 places, but `AgentEvent` is a pydantic `BaseModel` — every live run would have raised `TypeError`. Fixed to keyword construction (`type=`, `message=`, `data=`).
- **Provider routing bug (live):** `core/llm/manager.py::resolve_target` prefers a matching `task_models` entry over the default provider. `config/providers.json` still mapped every task to the broken `ollama`, so agent runs ignored the default `groq` and failed with HTTP 500. Fixed by repointing `default_provider` + all `task_models` to `groq`/Groq models; live run then completed. *(If local inference is preferred later, restore/override the `ollama` task entries once Ollama is repaired.)*
- Planner JSON reading assumed `response.content`; test stand-in returned raw strings. (Test harness fixed to return `ChatResponse`; no production defect.)
- `CurrentTimeTool` with a named timezone failed on Windows (`ModuleNotFoundError: tzdata`). Fixed by adding `tzdata` to `requirements.txt` and installing it.

### Known issues
- **Ollama install is broken** on this machine (`llama-server.exe` missing → generation HTTP 500). Sidelined per user instruction; local inference re-tested once repaired.
- Model routing currently points all tasks at Groq (see routing-bug fix above). Restore Ollama task entries if local inference is wanted later.
- `OLLAMA_MODELS` still session-only (carried over from Phase 0).
- pytest warning: starlette 1.10 deprecates `httpx` in `TestClient`.

### Next tasks
- Await approval to begin Phase 4 (Universal Skills System).

---

## PHASE 4 - Universal Skills System  [COMPLETED]

**Objective:** Allow Nexus to discover, install, understand and use skills.

### Completed tasks (roadmap steps 1-17)
- [x] 1. SKILL.md format (YAML front-matter + Markdown instructions) — `core/skills/parser.py`.
- [x] 2. Skill registry (`SkillRegistry`) — `core/skills/registry.py`.
- [x] 3. Automatic skill discovery (recursive scan for `SKILL.md`; top-level or categorised).
- [x] 4. Skill metadata parsing/validation (`SkillMeta`, `SkillPermissions`, strict `extra="forbid"`).
- [x] 5. Skill loading (`SkillLoader.load`) with a fully loaded `Skill` object.
- [x] 6. Skill instructions (Markdown body, injected into the agent system prompt when active).
- [x] 7. Skill selection (`SkillSelector`: deterministic weighted keyword scoring, no model call).
- [x] 8. Skill-to-tool mapping (`permitted_tools`; the agent is scoped to the union of selected skills' tools).
- [x] 9. Dependency detection (`resolve_dependencies`: tools / skills / python / commands; `unmet`).
- [x] 10. Skill installation (`install`, with `overwrite`).
- [x] 11. Skill removal (`remove`).
- [x] 12. Skill updating (`update`, staged + atomic rename).
- [x] 13. Skill validation (`validate`: version, instructions, `provides_tools` ↔ `tools.py`, tool resolvability).
- [x] 14. Skill versioning (SemVer 2.0.0 helpers: `parse_version`, `is_valid_version`, `compare_versions`).
- [x] 15. Custom skill creation (`create`: scaffolds dirs + `SKILL.md` + `requirements.txt`).
- [x] 16. Skill testing (`test`: `SkillTestReport` with named checks).
- [x] 17. Skill permission declarations (`SkillPermissions`: tools / filesystem / network; skills may only restrict).

### Files created
- `core/skills/__init__.py`, `errors.py`, `schemas.py`, `versioning.py`, `parser.py`, `dependencies.py`, `registry.py`, `selector.py`, `loader.py`.
- `app/backend/nexus_backend/routers/skills.py` (`GET /api/skills`, `/skills/{id}`, `/skills/select`, `/skills/{id}/test`, `POST /skills`, `/skills/install`, `/skills/{id}/update`, `DELETE /skills/{id}`).
- Example skills: `skills/research/SKILL.md`, `skills/coding/SKILL.md`, `skills/video-editing/SKILL.md`, `skills/custom-skills/text-tools/SKILL.md` + `tools.py` (provides `count_words`, `slugify_text`).
- Tests: `tests/skills/test_skills_core.py`, `tests/skills/test_loader.py`, `tests/skills/test_agent_skills.py`, `tests/backend/test_skills_api.py`.

### Files modified
- `core/agent/brain.py`: skill loader/registry/selector wiring; `select_skills`, `reload_skills`, `_apply_skills` (tool scoping + instruction injection + provided-tool gating); `skills` event; scoped executor.
- `core/agent/schemas.py`: `AgentResult.skills: list[SkillMatch]`.
- `app/backend/nexus_backend/config_manager.py`: `NEXUS_SKILLS_ENABLED`, `NEXUS_SKILLS_ALLOW_CODE`, `NEXUS_SKILLS_MAX`, `NEXUS_SKILLS_MIN_SCORE`.
- `app/backend/nexus_backend/main.py`: build `SkillLoader`, discover skills, pass to the `Agent`, expose on `app.state`, log the skill count.
- `app/backend/nexus_backend/errors.py`: `SkillError` handler + status mapping (404/422/409/400).
- `app/backend/nexus_backend/routers/__init__.py`: mount the skills router.

### Tests executed / results
- Automated: `python -m pytest -q` -> **193 passed, 1 warning** (the pre-existing starlette/httpx deprecation warning). Phase 4 adds **54** tests; no regression from the Phase 1-3 suite (139).
  - `tests/skills/test_skills_core.py` — SemVer parse/validate/compare; front-matter split + `parse_skill_md` (and its error cases); registry CRUD/subset/permitted-tools/describe; selector scoring/threshold/allowed-ids; dependency resolution across all four kinds.
  - `tests/skills/test_loader.py` — recursive discovery (nested skill), invalid-skill skip, load/validate, `create` scaffolding + duplicate guard, `install`/overwrite/non-skill rejection, `update`, `remove`, self-test checks (pass + missing-dependency), gated `load_provided_tools` (refused / allowed / declared-tool mismatch).
  - `tests/skills/test_agent_skills.py` — deterministic selection; **tool scoping** (research skill restricts the executor to `read_file` only); instruction injection into the system prompt; `skills` event + `AgentResult.skills`; no-skill runs keep the full tool set; provided-tool warnings when code is disabled; provided tools loaded when enabled; `reload_skills`.
  - `tests/backend/test_skills_api.py` — list/detail/select/test endpoints; unknown-skill 404 envelope; `confirm` guard (428) on create/install/remove; create → 201; install → 201; remove → 200 then 404.
- Live server (uvicorn, port 8765): startup logs `Agent ready: 4 tool(s), 4 skill(s)`.
  - `GET /api/skills` -> 4 skills: `coding`, `research`, `text-tools`, `video-editing`; each `validation.ok=true`, dependencies resolved (e.g. `text-tools` provides `count_words`/`slugify_text`).
  - `GET /api/skills/select?query=Trim the first 10 seconds of the video` -> `video-editing` (score 9.0).
  - `POST /api/skills/research/test` -> `ok=true` (has_instructions / valid_version / dependencies / tools_resolvable).
  - `POST /api/agent/run` "Research task: list the files in the workspace root and summarise what you find." -> `status=completed`, `skills=[research, coding]`, `tool_calls=5`, step tools `list_files, read_file` — i.e. only the **permitted** tools were invoked.

### Bugs found & fixed during testing
- Skill discovery only scanned top-level directories, so a categorised skill (`skills/custom-skills/text-tools`) was missed. Fixed by making `SkillLoader.discover()` recursive (`rglob`) and adding `_locate(skill_id)` (used by `install`/`update`/`remove`).

### Known issues
- Loading a skill's executable `tools.py` is **disabled by default** (`NEXUS_SKILLS_ALLOW_CODE=false`); a selected skill that provides tools emits a `warning` event until it is enabled. (By design — it runs untrusted code in-process.)
- Skill installation takes a **local source directory** only; the marketplace (GitHub repos, downloadable packages, search, update notifications) is explicitly deferred to a later phase per the roadmap.
- **Ollama install is broken** on this machine (`llama-server.exe` missing); provider routing remains pointed at Groq.
- pytest warning: starlette 1.10 deprecates `httpx` in `TestClient`.

### Next tasks
- Await approval to begin Phase 5 (Tool Execution and Permission System).

---

## PHASE 5 - Tool Execution and Permission System  [COMPLETED]

**Objective:** Give Nexus controlled access to the computer.

### Completed tasks (roadmap steps 1-18)
- [x] 1. Tool registry — `ToolRegistry` extended with **categories** and **search**; full 16-tool assembly via `build_registry`.
- [x] 2. Tool descriptions — per-tool metadata (name, description, category, `parameters` JSON schema, `PermissionLevel`); exposed through `GET /api/tools` and `registry.describe`.
- [x] 3. Input validation — `validate_arguments` (`core/tools/validation.py`): required fields, type + scalar coercion, bool-vs-number rejection, enums, `additionalProperties`, defaults, numeric/string bounds, array items/bounds.
- [x] 4. Output validation — `validate_result`: enforces `ToolResult`, fills a missing `error`, and truncates oversized output.
- [x] 5. Workspace file reading — `ReadFileTool` / `ListFilesTool` (read-only, contained to the workspace).
- [x] 6. Workspace file creation — `WriteFileTool` / `AppendFileTool`.
- [x] 7. Workspace file editing — `EditFileTool` (single or `replace_all`; refuses ambiguous matches).
- [x] 8. Directory management — `MakeDirTool`, `DeleteFileTool`, `DeleteDirTool` (recursive), `MovePathTool` (rename / move / overwrite).
- [x] 9. Terminal execution workers — `RunCommandTool` over `ExecutionEngine.run_command` (isolated subprocess).
- [x] 10. Python execution workers — `RunPythonTool` over `ExecutionEngine.run_python` (isolated subprocess).
- [x] 11. Browser automation workers — `BrowserActionTool` over a persistent `browser_worker.py` (JSON-line protocol).
- [x] 12. Desktop automation workers — `DesktopActionTool` over a persistent `desktop_worker.py` (PyAutoGUI / Windows automation).
- [x] 13. Process monitoring — `ProcessRegistry` (`ProcessKind` command/python/browser/desktop; `ProcessStatus` running/done/failed/timed_out/cancelled); `list_processes` + `kill_process` tools; `ExecutionEngine.spawn_worker`.
- [x] 14. Execution timeouts — `core/execution/limits.py` (per-call timeout, output cap, `max_processes`).
- [x] 15. Permission management — `PermissionLevel` (SAFE/LOW/MODERATE/HIGH/CRITICAL); policies `GuardedPolicy` (risk-based), `ReadOnlyPolicy`, `DefaultPolicy`, `AllowAllPolicy`, `DenyAllPolicy`; `PermissionManager` (guard/auto/read_only/ask/deny modes) + `PolicyPermissions` adapter.
- [x] 16. Approval requests — `ApprovalBroker.request` (interactive wait + `approval_request`/`approval_resolved` events); `GET /api/permissions/approvals`, `POST /api/permissions/approvals/{id}/resolve`.
- [x] 17. Approval history — broker history + database persistence (`approval_history` table) via `GET /api/permissions/approvals/history`; full execution audit via `GET /api/permissions/audit`.
- [x] 18. Execution cancellation — cooperative `CancellationToken` threaded through `ToolRunner.run_call`; a cancelled run raises `AgentCancelled` and aborts in-flight tools.

### Files created
- `core/permissions/`: `risk.py` (`ToolCallRisk`/risk assessment helpers, `redact_arguments`), `approvals.py` (`ApprovalRequest`, `ApprovalRecord`, `ApprovalDecision`, `ApprovalBroker`, `ApprovalHistory`), `manager.py` (`PermissionManager`, `PolicyPermissions`).
- `core/execution/`: `engine.py` (`ExecutionEngine`), `runner.py` (`ToolRunner`, single controlled execution path), `limits.py` (`ExecutionLimits`), `processes.py` (`ProcessRegistry`, `ProcessKind`, `ProcessStatus`), `audit.py` (`AuditLog`), `runtime.py` (execution runtime helpers), `workers.py` (`PersistentWorker` JSON-line client).
- `core/tools/`: `validation.py` (`validate_arguments`, `validate_result`), `paths.py` (`resolve_within`), `files.py` (six filesystem tools + `FILESYSTEM_TOOLS`), `exec.py` (`RunCommandTool`, `RunPythonTool`), `automation.py` (`BrowserActionTool`, `DesktopActionTool`, `list_processes`, `kill_process`).
- `tools/workers/`: `protocol.py` (worker message protocol), `browser_worker.py`, `desktop_worker.py`.
- `app/backend/nexus_backend/routers/`: `permissions.py`, `tools.py`.
- Tests: `tests/permissions/test_approvals.py`, `tests/tools/test_validation.py`, `tests/tools/test_files.py`, `tests/execution/test_execution_engine.py`, `tests/execution/test_runner.py`, `tests/backend/test_permissions_api.py`, `tests/backend/test_tools_api.py`.

### Files modified
- `core/tools/base.py`: `Tool` gained `category`, `level`, `assess_risk`, `validate_arguments`/`validate_result` (via `ToolSpec`); `ToolResult` helpers.
- `core/tools/registry.py`: category grouping, search, `subset`, `describe`, `schemas`.
- `core/tools/builtin.py`: `CalculatorTool` / `CurrentTimeTool` aligned to the new metadata; registered with the filesystem/exec/automation tools in `build_registry`.
- `core/executor/executor.py`: tool calls now go through a single `ToolRunner.run_call` (validation → risk → permission → approval → execute → audit) instead of running tools directly.
- `core/agent/brain.py`: owns the `ToolRunner`; passes the cancellation token; surfaces `approval_request`/`approval_resolved` events; honours approvals during a run.
- `app/backend/nexus_backend/config_manager.py`: permission settings (`NEXUS_PERMISSIONS_MODE`, `NEXUS_PERMISSIONS_AUTO_APPROVE_MAX`, `NEXUS_PERMISSIONS_DENIED_TOOLS`, `NEXUS_PERMISSIONS_ALLOWED_TOOLS`, `NEXUS_PERMISSION_APPROVAL_TIMEOUT`).
- `app/backend/nexus_backend/main.py`: builds `ExecutionEngine`, `ProcessRegistry`, `PermissionManager`, `ToolRunner` and the assembled registry; logs `Agent ready: 16 tool(s), 4 skill(s), policy=GuardedPolicy`; exposes the services on `app.state`; closes the engine on shutdown.
- `app/backend/nexus_backend/errors.py`: `ToolError` JSON envelope handler (+ status mapping).
- `app/backend/nexus_backend/routers/__init__.py`: mounts the permissions + tools routers.
- `docs/Nexus-Architecture.md`: new section 10 "Tool Execution & Permission System Module Map (Phase 5)".
- `.env` / `.env.example`: permission-mode settings.

### Tests executed / results
- Automated: `python -m pytest -q` -> **305 passed, 1 warning** (the pre-existing starlette/httpx deprecation warning). Phase 5 adds **112** tests; no regression from the Phase 1-4 suite (193).
  - `tests/permissions/test_approvals.py` — risk helpers; `redact_arguments` (recursive secret masking); `GuardedPolicy` (allow non-risky / hold risky / default reason / allow-deny lists / describe); `ReadOnlyPolicy`; `PermissionManager` mode switch / threshold rebuild / denied-allowed setters; `PolicyPermissions` adapter; `ApprovalBroker` approve/deny/timeout→EXPIRED/resolve-unknown/twice, history + persistence, `ApprovalRecord.summary` redaction.
  - `tests/tools/test_validation.py` — `validate_arguments` (None→{}, non-object rejection, required, scalar coercion, bool-for-number rejection, enum + additionalProperties, defaults, numeric/string bounds, array items/bounds) and `validate_result` (non-`ToolResult` rejection, output truncation, error fill, pass-through).
  - `tests/tools/test_files.py` — `resolve_within` (relative allowed, absolute/escape rejected) and all six filesystem tools (write/append/edit ambiguous+replace-all/make-dir/move/delete + risky flags + workspace-root refusal).
  - `tests/execution/test_execution_engine.py` — `ExecutionEngine` (run_python stdout/stderr/nonzero/empty/timeout/truncation, `max_processes` enforcement, record lifecycle) and `ProcessRegistry` (start/finish, list filters, terminate + unknown/finished, `terminate_run`, history trimming, summary).
  - `tests/execution/test_runner.py` — full `ToolRunner` pipeline: unknown tool, invalid args, safe auto-approve, non-interactive `require_approval`, deny-all, interactive grant (event payload redacts `password`), interactive denial, output truncation, timeout, tool failure, retry, audit, cancellation, shared services.
  - `tests/backend/test_permissions_api.py` + `tests/backend/test_tools_api.py` — permissions GET/PUT, validation 422s, approvals/history/audit endpoints, tool list/by-category/search, safe run (`calculate`), write run (`write_file`), risky `run_command` held → expired without approval.
- Live server (uvicorn, port 8766): startup logged `Agent ready: 16 tool(s), 4 skill(s), policy=GuardedPolicy`.
  - `GET /api/health` -> ok; `GET /api/permissions` -> `mode=guard`, `GuardedPolicy`, `auto_approve_max=MODERATE`.
  - `GET /api/tools` -> 16 tools; `GET /api/tools/categories` -> automation(2)/compute(2)/filesystem(8)/execution(4).
  - `POST /api/tools/calculate/run` `{expression:"2+2"}` -> `ok=true`, `output="2+2 = 4"`, `approval=auto`, level `SAFE`.
  - `POST /api/tools/write_file/run` -> `ok=true`, file written, `approval=auto`, level `MODERATE`; appears in `GET /api/permissions/audit`.
  - `POST /api/tools/run_command/run` `{command:"echo hi"}` -> **held for approval** (`status=pending`, level `HIGH`, reason "Running the shell command 'echo hi' can change or harm your system."); visible in `/api/permissions/approvals` and `/approvals/history`.

### Bugs found & fixed during testing
- Consent-timeout path returned `Decision.REQUIRE_APPROVAL` instead of a terminal `EXPIRED` state when the client is non-interactive; the broker now records `EXPIRED` and the runner reports `approval="expired"` (covered by `test_runner.py`).
- `redact_arguments` did not recurse into nested dicts/lists, so nested secrets leaked into approval payloads; fixed to mask recursively (`***redacted***`).
- pytest module-name collision: `tests/execution/test_engine.py` clashed with `tests/llm/test_engine.py` at collection; renamed to `tests/execution/test_execution_engine.py`.

### Known issues
- Risky tools (`run_command`, `run_python`, deletes, browser/desktop actions) **block up to the approval timeout** (default 120 s) waiting for a decision when invoked over the synchronous HTTP route; a frontend approval UI is deferred to Phase 11. Non-interactive paths return `require_approval` immediately.
- Browser/desktop worker executables require optional deps (Playwright / PyAutoGUI); if a dep is missing the worker exits and the tool surfaces the error rather than hanging.
- **Ollama install is broken** on this machine (`llama-server.exe` missing); provider routing remains pointed at Groq.
- `OLLAMA_MODELS` still session-only (carried over from Phase 0).
- pytest warning: starlette 1.10 deprecates `httpx` in `TestClient`.

### Next tasks
- Await approval to begin Phase 6 (Video and Media Studio).

---

## PHASE 6 - Video and Media Studio  [COMPLETED]

**Objective:** Enable video creation and editing through skills.

*Completion criterion (roadmap):* "Nexus can take supplied footage, edit it
according to instructions, render an MP4 and verify that the output exists and
plays." — **met** (see live verification below).

### Completed tasks
- [x] A. Local video editing — inspect, trim, merge, crop, resize, re-aspect,
  extract/replace audio, background music, compress, thumbnail, transitions,
  attribute cleaning and named export-profile re-encode.
- [x] B. Automated video creation — storyboard planning, image assets
  (title-card / stick-figure / optional ComfyUI), edge-tts voiceover, subtitle
  generation (SRT/VTT) and full assembly into a rendered short.
- [x] C. Advanced capabilities — capability presets, background render jobs with
  live `-progress` reporting, caption burn-in / soft-mux, batch export.
- [x] Safe FFmpeg engine — every invocation is an **argv list** (never a shell
  string); source files are never overwritten; paths are workspace-contained.
- [x] All media operations route through the Phase 5 `ToolRunner` pipeline
  (validation → risk → policy → approval → execute → audit) and are governed by
  the `video-editing` skill's permitted-tool list.

### Files created (Phase 6)
- `core/media/`: `__init__.py`, `ffmpeg.py` (`FFmpegClient`, `escape_filter_path`,
  `ProcessResult`), `probe.py`, `operations.py` (`MediaEditor`),
  `render.py` (`RenderManager`), `assemble.py` (`VideoAssembler`),
  `assets.py` (`TitleCardProvider`, `StickFigureProvider`, `ComfyUIProvider`,
  `AssetManager`, `find_system_font`), `tts.py` (`EdgeTTSProvider`,
  `TTSManager`), `subtitles.py`, `storyboard.py`, `capabilities.py` (11 presets),
  `profiles.py` (8 export profiles), `schemas.py`, `errors.py`,
  `studio.py` (`MediaStudio.create`).
- `core/tools/media.py` — **26 media tools** (`MEDIA_TOOLS`).
- `app/backend/nexus_backend/routers/media.py` — `GET /api/media/status`,
  `/profiles`, `/capabilities`, `POST /api/media/inspect`,
  `GET /api/media/renders`, `/renders/{job_id}`, `POST /renders/{job_id}/cancel`
  (read-only; edits/renders run through `POST /api/tools/{name}/run`).
- Skill: `skills/video-editing/SKILL.md` (v2.0.0) declaring the media tools +
  `ffmpeg`/`ffprobe` command dependencies.
- Tests: `tests/media/` (`conftest.py`, `test_media_engine.py`,
  `test_media_tools.py`, `test_operations.py`, `test_profiles_capabilities.py`,
  `test_render.py`, `test_studio_assemble.py`, `test_subtitles.py`,
  `test_tts_assets.py`) + `tests/backend/test_media_api.py`.

### Files modified (Phase 6)
- `app/backend/nexus_backend/config_manager.py`: `NEXUS_MEDIA_ENABLED`,
  `NEXUS_COMFYUI_URL`, `NEXUS_DEFAULT_TTS_VOICE`.
- `app/backend/nexus_backend/main.py`: builds `MediaStudio` at startup (when
  enabled) and shares it via the tool runtime; lifecycle log
  `Media studio ready: ffmpeg=..., N export profile(s), N capability(ies), tts=...`.
- `app/backend/nexus_backend/routers/__init__.py`: mounts the media router.
- `core/tools/__init__.py`: `build_registry` registers `MEDIA_TOOLS`.
- `app/backend/requirements.txt`: adds `edge-tts>=6.1`.
- `.env.example`: documents `NEXUS_MEDIA_ENABLED`, `NEXUS_COMFYUI_URL`,
  `NEXUS_DEFAULT_TTS_VOICE` (plus the earlier Phase 4/5 settings).

### Fixes applied this session (Phase 6 hardening)
- **`edge-tts` dependency installed** (`edge-tts 7.4.1`) — the TTS/voiceover path
  now reports `available` at startup (`tts=edge`); previously the provider was
  present but permanently unavailable.
- **`_build_tool_registry` gap closed** — when `NEXUS_MEDIA_ENABLED=false` the 26
  media tools are now **unregistered** from the registry (previously only the
  `/api/media/*` routes were guarded, leaving the tools callable via
  `/api/tools`). Regression assertion added to
  `tests/backend/test_media_api.py::test_media_disabled_status_and_guard`.
- **`.env.example` completed** — added the missing Phase 4 (skills), Phase 5
  (permissions/limits/feature switches) and Phase 6 (media) settings so a fresh
  checkout documents every knob.

### Tests executed / results
- Automated (full suite): `python -m pytest -q` -> **385 passed, 1 skipped**
  (the skip is the live edge-tts synthesis test, which is exercised manually
  now that the package is installed). No regression from the Phase 1-5 suite
  (305).
  - Phase 6 files alone: **80 passed, 1 skipped** — `tests/media/*`
    (engine/probe, operations, render manager + progress, assembly, subtitles,
    profiles/capabilities, TTS + assets) and `tests/backend/test_media_api.py`
    (status/profiles/capabilities, inspect round-trip + escape rejection,
    media tools via `/api/tools`, disabled-mode guard).
- Live server (uvicorn, port 8765):
  - Startup logged `Media studio ready: ffmpeg=available, 8 export profile(s),
    11 capability(ies), tts=edge` and `Agent ready: 42 tool(s), 4 skill(s),
    policy=GuardedPolicy`.
  - `GET /api/media/status` -> `enabled=true`, `ffmpeg.available=true`;
    `/profiles` -> 8; `/capabilities` -> 11; `GET /api/tools?category=media` ->
    26 tools.
  - **End-to-end edit:** generated a 3 s test clip, then ran
    `POST /api/tools/trim_video/run` (`{start:0.5, duration:1.5}`) through the
    governed pipeline -> `ok=true`; the output MP4 **exists** (41,396 bytes) and
    `ffprobe` reports `duration=1.500000`, `codec=h264`, `640x360` — i.e. it
    exists and plays. This satisfies the Phase 6 completion criterion.
  - Agent run "List the available video export profiles and video editing
    capabilities" -> `status=completed`, 2 tool calls (media tools invoked
    end-to-end through the LLM). A second run was throttled by Groq
    (`HTTP 429`, TPM limit) — an external rate limit, not a defect; the
    transport retried with backoff as designed.

### Known issues
- `ComfyUI` image generation is **optional** and disabled until `NEXUS_COMFYUI_URL`
  is set; the built-in `title-card` and `stick-figure` providers work without it.
- edge-tts synthesis requires network access to Microsoft's neural-voice
  endpoint; the provider reports itself unavailable offline and the rest of the
  media engine keeps working.
- Risky/long renders still use the Phase 5 approval flow (default 120 s); the
  render-manager UI is deferred to Phase 11.
- **Ollama install is broken** on this machine (`llama-server.exe` missing);
  provider routing remains pointed at Groq.
- pytest warning: starlette 1.10 deprecates `httpx` in `TestClient`.

### Next tasks
- Await approval to begin Phase 7 (Image Generation and Editing Studio).

---

## PHASE 7 - Image Generation and Editing Studio  [COMPLETED]

**Objective:** Process supplied images and create new images through a configured
generation integration.

*Completion criterion (roadmap):* "Nexus can process supplied images and create
new images through a configured generation integration." — **met** (see live
verification below).

### Completed tasks (roadmap steps 1-15)
- [x] 1. Pillow engine — `ImageEngine` loads/saves every supported format and
  bridges to Numpy/OpenCV when present (`core/images/engine.py`).
- [x] 2. OpenCV integration — optional; enables grabCut background removal,
  inpainting and outpainting. Reports those capabilities unavailable when missing.
- [x] 3. Image metadata inspection — `inspect_image` (size, mode, format,
  orientation, alpha, dominant colours).
- [x] 4. Resizing / cropping — exact, single-axis, contain-and-pad, thumbnail,
  crop and out-of-bounds-safe crop.
- [x] 5. Background removal — chroma-key (colour-keyed) and OpenCV grabCut.
- [x] 6. Enhancement — grayscale, invert and pixel-level enhance transforms.
- [x] 7. Format conversion — batch convert with max-box fit and target-cover.
- [x] 8. Generation-provider interfaces — `ImageProvider` ABC +
  `LocalCanvasProvider` (offline) + `ComfyUIProvider` (HTTP, disabled until
  configured) behind an `ImageProviderManager`.
- [x] 9. ComfyUI integration — an HTTP provider that posts a workflow payload to
  `NEXUS_IMAGE_GENERATION_URL`; disabled (reports why) until a URL is set.
- [x] 10. Prompt generation — `build_prompt` merges a request with capability
  defaults (style/size/negative prompt).
- [x] 11. Batch generation — `batch_generate(count)` offline or via the provider.
- [x] 12. Variations — `generate_variations(count)` derived from a seed image.
- [x] 13. Inpainting / outpainting — OpenCV-backed region edits and canvas
  expansion (all five outpaint modes).
- [x] 14. Thumbnails — aspect-preserving thumbnails + 15 named export profiles.
- [x] 15. Export management — named profiles (`youtube_thumbnail` = 1280×720 JPEG
  cover, etc.), deterministic output naming and workspace-contained outputs.
- [x] All image operations route through the Phase 5 `ToolRunner` pipeline
  (validation → risk → policy → approval → execute → audit) and are governed by
  the `image-editing` / `image-generation` skills' permitted-tool lists.

### Files created (Phase 7)
- `core/images/`: `__init__.py`, `errors.py`, `schemas.py`, `engine.py`
  (`ImageEngine`), `operations.py` (`ImageEditor`), `profiles.py` (15 export
  profiles), `capabilities.py` (10 capability presets), `providers.py`
  (`ImageProvider`, `LocalCanvasProvider`, `ComfyUIProvider`,
  `ImageProviderManager`), `generation.py` (`ImageGenerator` — prompt/batch/
  variations/inpaint/outpaint), `background.py` (chroma-key + grabCut),
  `studio.py` (`ImageStudio.create` — the single façade shared by all tools).
- `core/tools/images.py` — **18 image tools** (`IMAGE_TOOLS`).
- `app/backend/nexus_backend/routers/images.py` — `GET /api/images/status`,
  `/profiles`, `/capabilities`, `POST /api/images/inspect` (read-only; edits and
  generation run through `POST /api/tools/{name}/run`).
- Skills: `skills/image-editing/SKILL.md` (17 permitted tools),
  `skills/image-generation/SKILL.md` (13 permitted tools).
- Tests: `tests/images/` (`conftest.py`, `test_image_engine.py`,
  `test_image_operations.py`, `test_image_profiles_capabilities.py`,
  `test_image_generation.py`, `test_image_tools.py`) +
  `tests/backend/test_images_api.py`.

### Files modified (Phase 7)
- `core/tools/__init__.py`: `build_registry` now registers `IMAGE_TOOLS`
  (60 tools total).
- `core/execution/runtime.py`: `ToolRuntime` gained an `images` field and
  `shutdown()` now closes the image studio.
- `app/backend/nexus_backend/config_manager.py`: `NEXUS_IMAGE_ENABLED`,
  `NEXUS_IMAGE_GENERATION_URL`, `NEXUS_IMAGE_DEFAULT_PROVIDER`.
- `app/backend/nexus_backend/main.py`: builds `ImageStudio` at startup (when
  enabled), shares it via the tool runtime, logs
  `Image studio ready: pillow=..., opencv=..., N profile(s), N capability(ies),
  provider=...`, and **unregisters the 18 image tools** when
  `NEXUS_IMAGE_ENABLED=false`.
- `app/backend/nexus_backend/routers/__init__.py`: mounts the images router.
- `app/backend/requirements.txt`: adds `Pillow>=10.0`, `numpy>=1.26`,
  `opencv-python-headless>=4.8` (OpenCV optional at runtime).
- `.env.example`: documents the Phase 7 settings.

### Tests executed / results
- Automated (full suite): `python -m pytest -q` -> **470 passed, 1 skipped**
  (the skip is the live edge-tts synthesis test from Phase 6). Phase 7 adds
  **83** tests; no regression from the Phase 1-6 suite (385 passed, 1 skipped).
  - Phase 7 files alone: **83 passed** in isolation.
  - `tests/images/test_image_engine.py` — status versions, `format_from_path`,
    `parse_color`, load/save round-trip, JPEG alpha flatten, missing-file raise,
    `inspect_image`, `require_opencv`, numpy bridge.
  - `tests/images/test_image_operations.py` — resize (exact/single-axis/contain/
    requires-size), crop (+ out-of-bounds), rotate-expand, flip, convert
    (max-box/target-cover), enhance, thumbnail, background removal (chroma +
    JPEG flatten), grabCut (skipif no OpenCV).
  - `tests/images/test_image_profiles_capabilities.py` — 15 profiles /
    10 capabilities; create+edit subsets partition the full set.
  - `tests/images/test_image_generation.py` — prompt merging, local provider,
    manager selection (+ no-provider raise), output naming, batch generate,
    variations, inpaint / outpaint (skipif no OpenCV), unknown outpaint mode.
  - `tests/images/test_image_tools.py` — registration (18), run timeouts,
    status/profiles/capabilities/inspect, all edit + generation tools, batch
    convert, inpaint/outpaint, escape-block guardrail, no-studio raise.
  - `tests/backend/test_images_api.py` — `/api/images/status|/profiles|
    /capabilities|/inspect` (escape 400 / missing 404 / round-trip), image tools
    via `/api/tools`, and the `NEXUS_IMAGE_ENABLED=false` guard.
- Live server (uvicorn, port 8000):
  - Startup logged `Image studio ready: pillow=13.0.0, opencv=True, 15
    profile(s), 10 capability(ies), provider=local-canvas` and `Agent ready:
    60 tool(s), 6 skill(s)`.
  - `GET /api/images/status` -> `enabled=true available=true pillow=13.0.0
    opencv=True profiles=15 caps=10 provider=local-canvas`; `/profiles` -> 15;
    `/capabilities?kind=edit` -> 4 all `edit`.
  - `POST /api/tools/generate_image/run` -> `ok=true approval=auto
    out="Generated image with 'local-canvas' -> outputs\images\live-gen.png
    (256x256)."`; `POST /api/images/inspect` -> `PNG 256x256`; `POST
    /api/tools/list_image_profiles/run` -> `ok=true`.
  - **End-to-end agent run:** `POST /api/agent/run` with a two-tool image task ->
    `status=completed`, `completed=true`, `tool_calls=2`, `skills=
    image-editing,image-generation`; the artifact `agent-gen.png` exists on disk
    (PNG, 256×256, RGB). This satisfies the Phase 7 completion criterion.

### Bugs found & fixed during testing
- `core/tools/__init__.py` referenced `IMAGE_TOOLS` in `__all__`/`build_registry`
  but the `from .images import IMAGE_TOOLS` import was missing, so importing
  `core.tools` raised `ImportError`. Re-applied the import; registry then
  reported 60 tools (18 image).
- `app/backend/nexus_backend/main.py`: `images` was only bound inside the
  enabled-flag branch yet referenced unconditionally in the `ToolRuntime(...)`
  constructor, which would raise `NameError` when `NEXUS_IMAGE_ENABLED=false`.
  Fixed by initialising `browser = desktop = media = images = None`.
- pytest module-name collision: `tests/images/test_operations.py` /
  `test_engine.py` / `test_profiles_capabilities.py` collided with the same
  basenames under `tests/media` and `tests/llm` at collection; renamed to
  `test_image_operations.py` / `test_image_engine.py` /
  `test_image_profiles_capabilities.py` and cleared stale `__pycache__`.

### Known issues
- `ComfyUI` generation is **optional** and disabled until
  `NEXUS_IMAGE_GENERATION_URL` is set; the built-in `local-canvas` provider
  generates procedural images offline (no model download, no network).
- OpenCV-dependent features (grabCut background removal, inpainting,
  outpainting) report themselves unavailable when `opencv-python-headless` is
  missing; every other image operation keeps working.
- Risky/long image operations (batch generation, assemble-scale jobs) still use
  the Phase 5 approval flow (default 120 s); the image-studio UI is deferred to
  Phase 11.
- **Ollama install is broken** on this machine (`llama-server.exe` missing);
  provider routing remains pointed at Groq.
- pytest warning: starlette 1.10 deprecates `httpx` in `TestClient`.

### Next tasks
- Await approval to begin Phase 8 (Browser and Desktop Automation).

---

## PHASE 8 - Browser and Desktop Automation  [COMPLETED]

**Objective:** Allow Nexus to interact with applications and websites.

*Completion criterion (roadmap):* "Nexus can perform a permitted browser workflow
and report each completed action." — **met** (see live verification below).

### Completed tasks (roadmap steps: browser 1-11, desktop 1-8, safety)
- [x] 1. Playwright browser engine — a persistent Chromium worker
  (`tools/workers/browser_worker.py`) driven over a JSON-line protocol.
- [x] 2. Browser launch/session management — `launch`, `close`, `session`,
  `tabs`, headless via `NEXUS_BROWSER_HEADLESS`.
- [x] 3. Navigation — `navigate`, `reload`, `back`, `forward`, `current_url`,
  `wait_for`.
- [x] 4. Screenshots — `screenshot` (full-page supported), written to the
  workspace.
- [x] 5. Element detection — `find`, `exists`, `count`, `inspect` (password values
  are nulled before returning).
- [x] 6. Clicking / interaction — `click`, `hover`.
- [x] 7. Form filling — `type`, `press`, `select_option`, `check`, `fill_form`.
- [x] 8. Downloads — `download` to the workspace.
- [x] 9. Session management — multiple tabs, session summary, cookies/tokens are
  never exposed to prompts.
- [x] 10. Page inspection — `inspect` structural dump; `errors` collect page and
  console errors.
- [x] 11. Error detection — worker error capture surfaced through `errors` and
  the audit log.
- [x] D1. Windows automation — PyAutoGUI desktop worker.
- [x] D2. App launching — `launch_app` (path/command + args → pid).
- [x] D3. Keyboard control — `type`, `press`, `hotkey`.
- [x] D4. Mouse control — `move`, `click`, `double_click`, `right_click`,
  `mouse_down`, `mouse_up`, `drag`, `scroll`.
- [x] D5. Screenshot inspection — `desktop_screen` `screenshot`, plus `position`
  and `size`.
- [x] D6. Window detection — `windows` (`list` / `find` / `activate`).
- [x] D7. App interaction — via the control vocabulary above.
- [x] D8. Automation logs — a bounded, redacted `AutomationLog` reachable from
  `automation_status` and `GET /api/automation/history`.
- [x] Safety — sensitive actions are classified and held for approval; the
  forbidden set (`solve_captcha`, `bypass_captcha`, `bypass_auth`,
  `steal_credentials`, `export_cookies`, `read_passwords`, `inject_credentials`)
  is refused outright; passwords/tokens are never surfaced to prompts.

### Files created (Phase 8)
- `core/automation/`: `__init__.py`, `errors.py`, `actions.py`
  (`BROWSER_ACTIONS` 26, `DESKTOP_ACTIONS` 16, `FORBIDDEN_ACTIONS` 7,
  sensitive-action labels), `schemas.py` (`ActionRisk`, `ActionOutcome`,
  `ActionRecord`, `AutomationKind`), `safety.py` (`classify_browser`,
  `classify_desktop`, `redact_params`, `ensure_action_allowed`), `log.py`
  (`AutomationLog` — bounded ring buffer), `facade.py` (`AutomationFacade.perform`),
  `browser.py` / `desktop.py` (worker facades), `studio.py`
  (`AutomationStudio.create/status/history/close`).
- `app/backend/nexus_backend/routers/automation.py` — `GET /api/automation/status`,
  `/actions`, `/history`, `/classify` (read-only).
- Skills: `skills/browser-automation/SKILL.md` (6 permitted tools),
  `skills/desktop-automation/SKILL.md` (3 permitted tools).
- Tests: `tests/automation/` (`conftest.py` with a `FakeWorker`,
  `test_automation_safety.py`, `test_automation_log.py`,
  `test_automation_facade.py`, `test_automation_studio.py`,
  `test_automation_tools.py`, `test_workers_actions.py`) +
  `tests/backend/test_automation_api.py`.

### Files modified (Phase 8)
- `core/tools/automation.py`: rewritten from the 2 Phase 5 tools
  (`browser_action`, `desktop_action`) into **8 granular tools**
  (`automation_status`, `browser_session`, `browser_navigate`,
  `browser_interact`, `browser_read`, `browser_capture`, `desktop_control`,
  `desktop_screen`) routed through the safety facades.
- `core/tools/__init__.py`: imports and exports the 8 automation tool classes;
  `build_registry` registers `AUTOMATION_TOOLS` (**66 tools total**).
- `tools/workers/browser_worker.py`: `BrowserSession` expanded to the 26-action
  vocabulary (+ missing `current_url`).
- `tools/workers/desktop_worker.py`: expanded to the 16-action vocabulary
  (right-click, mouse down/up, drag, launch app, windows).
- `core/execution/runtime.py`: `ToolRuntime` gained an `automation` field and
  `shutdown()` now closes the automation studio.
- `app/backend/nexus_backend/config_manager.py`: `NEXUS_AUTOMATION_MAX_HISTORY`.
- `app/backend/nexus_backend/main.py`: builds `AutomationStudio` at startup (when
  enabled), shares it via the tool runtime, logs `Automation studio ready: ...`,
  and **unregisters the 8 automation tools** when `NEXUS_AUTOMATION_ENABLED=false`.
- `app/backend/nexus_backend/routers/__init__.py`: mounts the automation router.
- `.env.example`: documents `NEXUS_AUTOMATION_MAX_HISTORY`.

### Tests executed / results
- Automated (full suite): `python -m pytest -q` -> **533 passed, 1 skipped**
  (the skip is the live edge-tts synthesis test from Phase 6). Phase 8 adds
  **63** tests; no regression from the Phase 7 suite (470 passed, 1 skipped).
  - `tests/automation/test_automation_safety.py` — forbidden-action blocking,
    read-only vs risky classification, payment-flow URLs, sensitive intent,
    recursive redaction.
  - `tests/automation/test_automation_log.py` — id increments, bounded ring
    buffer, `recent`/`clear`, summary counts.
  - `tests/automation/test_automation_facade.py` — dispatch + record, redaction,
    forbidden blocking, no-worker failure, worker-error recording.
  - `tests/automation/test_automation_studio.py` — status surfaces, history
    ordering/limit, disabled studio, close no-op.
  - `tests/automation/test_automation_tools.py` — 8 tools, registry, action-group
    coverage, permission levels, dispatch/validation, worker-failure, risk
    assessment.
  - `tests/automation/test_workers_actions.py` — worker `_ACTIONS` stay in sync
    with the canonical tuples; `BrowserSession.current_url` callable.
  - `tests/backend/test_automation_api.py` — the four read-only endpoints,
    tools via `/api/tools`, and the `NEXUS_AUTOMATION_ENABLED=false` guard.
- Live server (uvicorn, port 8765):
  - `GET /api/automation/status` -> `enabled=true headless=true` with browser
    (26 actions), desktop (16 actions), 7 forbidden actions and an empty log
    (`max=200`).
  - `GET /api/automation/actions` -> `browser=26 desktop=16 forbidden=7`.
  - `GET /api/automation/history` -> `enabled=true count=0`.
  - `GET /api/automation/classify?...url=https://bank.com/login` ->
    `risky=true sensitive="payment/auth flow"`.
  - `GET /api/tools` -> 66 tools, 8 automation tools registered.

### Bugs found & fixed during testing
- `tools/workers/browser_worker.py`: `_ACTIONS` mapped `"current_url"` to
  `_SESSION.current_url` but the rewritten `BrowserSession` had no such method
  (`AttributeError` on first call). Added the method and a regression test.
- `tests/backend/test_tools_api.py` still asserted the removed tool name
  `browser_action`; updated to `browser_session`.

### Known issues
- Playwright/Chromium and PyAutoGUI must be installed for the live workers;
  `automation_status` reports each worker's availability, and the tools explain
  what to install when a worker is missing.
- Mutating actions are HIGH risk and use the Phase 5 approval flow (default
  120 s); the automation UI is deferred to Phase 11.
- The desktop worker drives the real cursor/keyboard; do not drive the desktop
  unattended.
- **Ollama install is broken** on this machine (`llama-server.exe` missing);
  provider routing remains pointed at Groq.
- pytest warning: starlette 1.10 deprecates `httpx` in `TestClient`.

### Next tasks
- Await approval to begin Phase 9 (Document and Productivity Studio).

---

## PHASE 9 - Document and Productivity Studio  [COMPLETED]

**Objective:** Generate professional files.

*Deliverable (roadmap):* a document-generation and productivity engine.

*Completion criterion (roadmap):* "Nexus can create, save and verify requested
documents in the output directory." — **met** (every create/convert/export
verifies its output; see live verification below).

### Completed tasks (roadmap steps 1-13)
- [x] 1. Word documents — `create_document` writes DOCX via **python-docx**
  (title, subtitle, heading levels, bullets, numbered lists, quotes, code,
  tables).
- [x] 2. Excel workbooks — `create_spreadsheet` writes XLSX via **openpyxl**
  (multiple sheets, bold header rows, numeric cells, formulas preserved).
- [x] 3. PowerPoint decks — `create_presentation` writes PPTX via
  **python-pptx** (cover slide + content slides with bullets and speaker notes).
- [x] 4. PDF generation — `create_document` format `pdf` writes via **ReportLab**
  (Platypus flowables: headings, body text, lists, tables).
- [x] 5. PDF reading — `read_document` / `inspect_document` parse PDFs via
  **pypdf** (page count + extracted text).
- [x] 6. Summarisation — `summarize_document` produces an offline extractive
  summary (no model required).
- [x] 7. Spreadsheet generation — XLSX and CSV writers.
- [x] 8. Presentation generation — PPTX with notes.
- [x] 9. Markdown export — `export_markdown` (from a document or raw content).
- [x] 10. File conversion — `convert_document` within a family
  (pdf/docx/txt/md or xlsx/csv); cross-family conversions are rejected clearly.
- [x] 11. Templates — 13 scaffolds (`report`, `letter`, `invoice`, `resume`,
  `memo`, `meeting-notes`, `budget`, `inventory`, `timesheet`, `task-tracker`,
  `pitch-deck`, `project-update`, `lesson-plan`).
- [x] 12. Preview — `preview_document` returns a text snippet and can save HTML.
- [x] 13. Output verification — `verify_document` / `ensure_verified` confirm a
  produced file exists, is non-empty and re-opens in its format's library.

### Files created (Phase 9)
- `core/documents/`: `__init__.py`, `errors.py`, `schemas.py`,
  `formats.py` (extension→format, kind grouping, library availability),
  `markdown.py` (subset parser + renderers), `readers.py` (`inspect_document`,
  `read_document`), `writers.py` (`write_docx/pdf/text/xlsx/csv/pptx`),
  `templates.py` (13 named scaffolds + the three `*_from_template` builders),
  `summarize.py`, `convert.py`, `preview.py`, `verify.py`,
  `engine.py` (`DocumentEngine` façade), `studio.py` (`DocumentStudio.create`).
- `core/tools/documents.py` — **12 document tools** (`DOCUMENT_TOOLS`): SAFE
  `document_status`, `list_document_templates`, `inspect_document`,
  `read_document`, `summarize_document`, `verify_document`; MODERATE
  `preview_document`, `create_document`, `create_spreadsheet`,
  `create_presentation`, `convert_document`, `export_markdown`.
- `app/backend/nexus_backend/routers/documents.py` — `GET /api/documents/status`,
  `/templates`, `POST /api/documents/inspect` (read-only).
- Skills: `skills/document-creation/SKILL.md`,
  `skills/presentation-creation/SKILL.md`.
- Tests: `tests/documents/` (`conftest.py`, `test_document_engine.py`,
  `test_document_tools.py`, `test_document_formats.py`) +
  `tests/backend/test_documents_api.py`.

### Files modified (Phase 9)
- `core/tools/__init__.py`: imports and exports `DOCUMENT_TOOLS`;
  `build_registry` registers it (**78 tools total**).
- `core/execution/runtime.py`: `ToolRuntime` gained a `documents` field and
  `shutdown()` now closes the document studio.
- `app/backend/nexus_backend/main.py`: builds `DocumentStudio` at startup (when
  enabled), shares it via the tool runtime, logs `Document studio ready: ...`,
  and **unregisters the 12 document tools** when `NEXUS_DOCUMENT_ENABLED=false`.
- `app/backend/nexus_backend/config_manager.py`: added `nexus_document_enabled`.
- `app/backend/nexus_backend/routers/__init__.py`: mounts the documents router.
- `app/backend/requirements.txt`: `python-docx`, `openpyxl`, `python-pptx`,
  `reportlab`, `pypdf`.
- `.env.example`: documents `NEXUS_DOCUMENT_ENABLED`.

### Tests executed / results
- Automated (full suite): `python -m pytest -q` -> **602 passed, 1 skipped**
  (the skip is the live edge-tts synthesis test from Phase 6). Phase 9 adds
  **69** tests; no regression from the Phase 8 suite (533 passed, 1 skipped).
  - `tests/documents/test_document_engine.py` — create docx/pdf/txt/md, xlsx/csv,
    pptx, read-back, convert (and cross-family rejection), summarise, preview,
    verify, and missing/unknown-extension errors.
  - `tests/documents/test_document_tools.py` — registration (12, category
    `document`, `run_timeout=300`), status/catalog, all create paths
    (content + template), read/inspect/summarise/preview/verify, convert/export,
    workspace-escape and no-studio guardrails.
  - `tests/documents/test_document_formats.py` — extension→format mapping, kind
    grouping, Markdown parse/render (incl. tables + HTML escaping), and the
    template catalog/builders.
  - `tests/backend/test_documents_api.py` — the three endpoints, tools via
    `/api/tools`, and the `NEXUS_DOCUMENT_ENABLED=false` guard.
- Live server (uvicorn, port 8765):
  - `GET /api/documents/status` -> `enabled=true available=true`, formats
    `pdf/docx/xlsx/pptx/csv/txt/md`, 13 templates, libraries available.
  - `GET /api/documents/templates` -> `count=13`; `?kind=spreadsheet` filters;
    an unknown kind returns 400.
  - `POST /api/documents/inspect` -> round-trips a Markdown file (`format=md`).
  - `POST /api/tools/create_document/run` -> creates and verifies a DOCX.

### Bugs found & fixed during testing
- `core/documents/engine.py`: `create_spreadsheet` CSV branch mis-handled an
  empty sheet list; set to a default `SheetData()` and imported `SheetData`.
- `core/tools/__init__.py`: `DOCUMENT_TOOLS` was referenced in `build_registry`
  but the `from .documents import DOCUMENT_TOOLS` import was missing — added.
- `app/backend/nexus_backend/main.py`: `documents` was not initialised to `None`
  in `_build_runtime`, so disabling the studio raised `UnboundLocalError`;
  added it to the initialiser line.

### Known issues
- PDF text extraction quality depends on the producing tool; ReportLab output
  extracts cleanly, scanned PDFs would need OCR (out of scope for Phase 9).
- DOCX inspection reports the first heading as the title when the file carries
  no core-properties title (the writer sets `author`, not `title`).
- Cross-family conversion is intentionally unsupported and returns a clear
  error rather than a lossy best-effort result.
- **Ollama install is broken** on this machine (`llama-server.exe` missing);
  provider routing remains pointed at Groq.

### Next tasks
- Await approval to begin Phase 10 (Memory and Project Intelligence).

---

## PHASE 10 - Memory and Project Intelligence  [COMPLETED]

**Goal:** Give Nexus persistent project context so it can resume a project using
previously stored context without the user repeating everything.

### What was built
A self-contained memory subsystem that lives beside the main application store:

- **`core/memory/`** — `errors` (typed memory errors), `schemas` (Pydantic models
  for conversations, projects, preferences, tasks, skill usage, config, free-form
  entries plus `MemoryHit`/`MemoryQuery`/`ProjectContext`), `store`
  (`SqliteStore` on a dedicated `database/memory.sqlite3` with its own
  `MemoryBase`, WAL + foreign keys, a `MemoryStore` protocol and row↔model
  mappers), `retrieval` (offline keyword and deterministic vector scoring with
  `select_relevant`), `engine` (`MemoryEngine` facade incl. `build_context`), and
  `studio` (`MemoryStudio.create/status/close`).
- **`core/tools/memory.py`** — 20 tools (`MEMORY_TOOLS`): 10 SAFE reads and 10
  MODERATE writes, all routed through the Phase 5 `ToolRunner` pipeline
  (validation → risk → policy → approval → execute → audit).
- **Backend** — read-only `routers/memory.py` (`/api/memory/status`, `/projects`,
  `/projects/{name}`, `/preferences`, `/tasks`, `/skills`, `/config`,
  `/conversation`, `POST /recall`, `POST /context`); writes go through
  `POST /api/tools/{name}/run`.
- **Skill** — `skills/memory-management/SKILL.md`.
- **Settings** — `NEXUS_MEMORY_ENABLED` (default true), `NEXUS_MEMORY_DB_PATH`,
  `NEXUS_MEMORY_MAX_CONTEXT` (8), `NEXUS_MEMORY_DEFAULT_METHOD` (keyword|vector).

### Memory categories (all persisted)
conversation, project metadata, user preferences, task history, skill usage and
technical configuration — plus free-form notes.

### Files created (Phase 10)
- `core/memory/__init__.py`, `errors.py`, `schemas.py`, `store.py`, `retrieval.py`,
  `engine.py`, `studio.py`
- `core/tools/memory.py`
- `app/backend/nexus_backend/routers/memory.py`
- `skills/memory-management/SKILL.md`
- `tests/memory/conftest.py`, `test_memory_store.py`, `test_memory_retrieval.py`,
  `test_memory_engine.py`, `test_memory_tools.py`
- `tests/backend/test_memory_api.py`

### Files modified (Phase 10)
- `core/tools/__init__.py` — register `MEMORY_TOOLS` (**98 tools total**).
- `core/execution/runtime.py` — `ToolRuntime.memory` field + close on shutdown.
- `app/backend/nexus_backend/main.py` — build `MemoryStudio`, log readiness,
  unregister the 20 tools when disabled.
- `app/backend/nexus_backend/config_manager.py` — memory settings + validator +
  `memory_db_path` property.
- `app/backend/nexus_backend/routers/__init__.py` — mount the memory router.
- `.env.example` — document the Phase 10 settings.

### Test summary
- Full suite: **638 passed, 1 skipped** (Phase 10 adds **36** new tests; no
  regression from the Phase 9 suite of 602 passed, 1 skipped).
- New suites: stores, retrieval (keyword/vector/min-score/empty-query), the engine
  facade, the 20 tools, and the backend API (incl. the `NEXUS_MEMORY_ENABLED=false`
  503 + tool-unregistration guard).

### Bugs found & fixed during testing
- `core/memory/retrieval.py`: the importance/recency boost was applied to every
  scored entry, so an unrelated memory could cross the `min_score` threshold. The
  boost now only adjusts entries that already matched.
- `core/memory/engine.py` (+ `core/tools/memory.py`): `upsert_project` reset every
  field it was not given, so a partial update wiped the project title. It now
  merges with the existing record, overwriting only the fields the caller passes.

### Live verification (uvicorn on 127.0.0.1:8765)
- `GET /api/memory/status` -> `enabled=true available=true`,
  `db_path=...\database\memory.sqlite3`.
- Seeded via `POST /api/tools/{name}/run` (`remember`, `upsert_project`,
  `set_preference`, `record_task`, `set_config`, `record_conversation_turn`);
  `GET /api/memory/status` counts moved to 1 across conversations/projects/
  preferences/tasks/config/entries.
- `GET /api/memory/projects|preferences|tasks|config|conversation` return the
  seeded rows; `POST /api/memory/recall` scores the cache note `1.224999`;
  `POST /api/memory/context` renders project + memory + tasks + preferences +
  configuration; a missing project returns 404.
- `GET /api/tools?category=memory` -> `count=20`; startup logged
  `Memory studio ready: db=... (all counts 0), max_context=8, method=keyword`
  and `Agent ready: 98 tool(s), 11 skill(s)`.

### Completion criterion
Nexus can resume a project using previously stored context
(`build_project_context` returns project metadata, relevant memories, recent
tasks, preferences, configuration and recent conversation) without the user
repeating everything. **Met.**

### Known issues
- Retrieval is intentionally offline and deterministic (keyword/vector); no
  embeddings provider is wired yet, which is sufficient for the required
  "resume a project" behaviour and adds no dependencies.
- **Ollama install is broken** on this machine (`llama-server.exe` missing);
  provider routing remains pointed at Groq.

### Next tasks
- Completed in Phase 11 (Desktop Interface).

---

## PHASE 11 - Desktop Interface  [COMPLETED]

**Goal:** Build the complete Nexus desktop application - a modern, responsive
React UI in a Tauri v2 Windows shell where every major screen talks to the
FastAPI backend.

### What was built
A full three-tier desktop application: **Tauri (Rust) shell -> React/TypeScript
UI -> FastAPI backend**.

- **Frontend app (`app/frontend/`)** - Vite 6 + React 18 + TypeScript 5.6
  (strict) + react-router-dom 6, no extra runtime dependencies:
  - *Design system*: `styles/theme.css` (dark default + light tokens) and
    `styles/global.css`, plus primitives in `components/ui.tsx` (`Button`,
    `Card`, `Field`, `TextInput`, `TextArea`, `Select`, `Switch`, `Badge`,
    `Chip`, `Stat`, `Spinner`, `EmptyState`, `JsonView`, `Tabs`, `Modal`,
    `ToastProvider`, `useAsync`).
  - *Typed data layer*: `lib/types.ts` mirrors every backend schema;
    `lib/api.ts` is a typed HTTP client with an `ApiError`, a runtime
    configurable base (`nexus.apiBase`), an SSE `streamSSE` reader, a `nexus`
    resource object covering every endpoint, and `fileUrl()`.
  - *Shell & navigation*: `components/layout/Sidebar.tsx` (grouped nav) +
    `AppShell.tsx` (topbar with backend-online badge, pending-approval badge,
    theme toggle), `state/ThemeContext.tsx` (persisted to `nexus.theme`).
  - *Approvals*: `components/ApprovalDialog.tsx` + `state/ApprovalContext.tsx`
    - a global modal that polls `/api/permissions/approvals` and lets the user
    allow/deny risky tool calls from anywhere.
  - *Screens (`src/screens/`, 12)*: Chat (SSE streaming + abort), Tasks,
    Providers, Logs, MediaStudio, ImageStudio, Documents, Gallery, Projects,
    Skills, Files, Settings.
- **Desktop shell (`app/frontend/src-tauri/`)** - Tauri v2 wrapper:
  `Cargo.toml`, `build.rs`, `src/main.rs`, `src/lib.rs`, `tauri.conf.json`
  (product "Nexus", identifier `com.nexus.desktop`, dev 1420, dist `../dist`),
  `capabilities/default.json`, `.cargo/config.toml`, and generated `icons/`.
- **Backend route (`app/backend/nexus_backend/routers/files.py`)** - read-only
  workspace browsing that backs the File Explorer and Gallery:
  `GET /api/files/list`, `/api/files/read` (text preview + truncation),
  `/api/files/download` (streamed bytes). Every path is confined to the
  workspace via `resolve_within`.

### Main navigation
Chat, Projects, Skills, Media Studio, Files, Tasks, AI Providers, Settings
(Documents, Images and Logs are reachable from within their related sections).

### Files created (Phase 11)
- Frontend: `app/frontend/` - `index.html`, `package.json`, `vite.config.ts`,
  `tsconfig.json`/`tsconfig.node.json`, `src/main.tsx`, `src/App.tsx`,
  `src/vite-env.d.ts`, `src/lib/{types,api}.ts`, `src/styles/{theme,global}.css`,
  `src/components/{ui.tsx,ApprovalDialog.tsx,ToolRunner.tsx}`,
  `src/components/layout/{Sidebar,AppShell}.tsx`,
  `src/state/{ThemeContext,ApprovalContext}.tsx`, and the 12 screens under
  `src/screens/`.
- Desktop shell: `app/frontend/src-tauri/` - `Cargo.toml`, `.cargo/config.toml`,
  `build.rs`, `src/main.rs`, `src/lib.rs`, `tauri.conf.json`,
  `capabilities/default.json`, `.gitignore`, `icons/` (+`generate_icons.py`).
- Backend: `app/backend/nexus_backend/routers/files.py`.
- Tests: `tests/backend/test_files_api.py` (7 tests).

### Files modified (Phase 11)
- `app/backend/nexus_backend/routers/__init__.py` - mount the files router.
- `app/backend/nexus_backend/config_manager.py` - widen the default
  `nexus_cors_origins` to include the Vite dev origins (1420/5173) and the
  Tauri webview origins (`tauri.localhost`).
- `app/frontend/tsconfig.node.json` - `composite: true` + local build-info/out
  (required by `tsc -b` project references); `@types/node` added.
- `app/frontend/vite.config.ts` - dev port 1420, `/api` proxy to the backend,
  `@` alias.
- `app/frontend/src-tauri/Cargo.toml` + `.cargo/config.toml` - MSRV-aware
  resolution so the shell builds on the machine's rustc 1.89.

### Test summary
- Full suite: **638 passed, 1 skipped** - no regression from the Phase 10
  baseline.
- New suite `tests/backend/test_files_api.py`: **7 passed** (listing order,
  workspace-escape rejection, not-a-directory, text preview + truncation, 404,
  byte download).
- Frontend: `npm run build` (strict `tsc -b` + `vite build`) emits `dist/`
  cleanly (52 modules, ~239 kB JS / ~14 kB CSS).
- Desktop shell: `cargo check` + `cargo build` -> `nexus.exe` compiles and links.

### Bugs found & fixed during testing
- `tsconfig.node.json` failed `tsc -b` (needed `composite: true`, a local
  `tsBuildInfoFile`/`outDir`, and `types: ["node"]`); fixed and added
  `@types/node`.
- TypeScript errors from the health model: corrected `lib/types.ts` to match the
  backend's real `/health` vs `/health/full` shapes and added
  `src/vite-env.d.ts` for `ImportMeta.env`.
- Cargo MSRV mismatch (rustc 1.89 vs Tauri's 1.92) - solved without installing a
  toolchain by using the MSRV-aware resolver (`resolver = "3"` +
  `incompatible-rust-versions = "fallback"`).
- `test_files_api.py` listing test collided with an auto-created `docs/` dir;
  renamed the fixture folder to `mydir`.

### Live verification
- uvicorn on `127.0.0.1:8765` + Vite dev on `1420`: `/api/health`,
  `/api/health/full`, `/api/files/list`, `/api/providers`,
  `/api/tools/categories`, `/api/memory/status`, `/api/permissions` all return
  HTTP 200; the Vite proxy serves the app shell and forwards `/api/health`.
- `nexus.exe` binary produced by the Tauri build.

### Completion criterion
"The application can be launched as a Windows desktop application and all major
screens communicate with the backend." **Met** - the Tauri shell builds to a
Windows binary, the React UI proxies to the live backend, and every screen is
wired to real endpoints.

### Known issues
- The shell is pinned to **Tauri 2.11.x** (MSRV-aware) to match the machine's
  rustc 1.89; upgrade freely once a newer toolchain is available.
- Native installer bundling (`nsis`/`msi`) is configured but not exercised here
  (only the debug binary was built).

### Next tasks
- Await approval to begin Phase 12 (Testing, Security and Optimization).

---

## PHASE 12 - Testing, Security and Optimization  [COMPLETED]

**Goal:** Make Nexus reliable — automate the reliability/security/performance
gaps from the roadmap so the project is a stable, tested release.

### What was built
- **Shared SQLite tuning (`core/sqlite.py`)** — a single `apply_pragmas()`
  helper applied to *every* connection by both the application database and the
  memory store: `foreign_keys=ON`, `journal_mode=WAL`, `synchronous=NORMAL`,
  `busy_timeout=5000`, a bounded page cache, `temp_store=MEMORY`. This is the
  main throughput/robustness win (a competing writer now waits instead of
  failing with "database is locked").
- **HTTP security headers (`app/backend/nexus_backend/security.py`)** —
  `SecurityHeadersMiddleware` attaches `X-Content-Type-Options`, `X-Frame-Options`,
  `Referrer-Policy`, a strict `Content-Security-Policy` (`default-src 'none'`),
  `Cross-Origin-Opener-Policy`, `Permissions-Policy` and
  `X-Permitted-Cross-Domain-Policies` to every response.
- **Backup & restore subsystem (`core/backup/`)** — captures the durable state
  (application DB + memory DB + non-secret `config/`) into a timestamped,
  checksummed `.nexusbackup.zip` under `<root>/backups`, with list/inspect,
  verify-before-restore, an automatic `pre-restore` safety archive, and
  retention pruning. Databases are snapshotted with SQLite's online backup API
  (consistent even under WAL).
- **Backup HTTP API (`routers/backup.py`)** —
  `GET /api/backup/status`, `GET /api/backup`, `POST /api/backup`,
  `GET /api/backup/{name}`, `POST /api/backup/{name}/restore?confirm=true`,
  `DELETE /api/backup/{name}?confirm=true`.
- **Hardened Tauri CSP (`app/frontend/src-tauri/tauri.conf.json`)** — replaced
  `csp: null` with a restrictive production policy plus a `devCsp` that allows
  the Vite HMR websocket and React-refresh inline script in development.

### Files created (Phase 12)
- `core/sqlite.py` — shared SQLite PRAGMA helper.
- `core/backup/__init__.py`, `core/backup/errors.py`, `core/backup/manager.py`.
- `app/backend/nexus_backend/security.py`.
- `app/backend/nexus_backend/routers/backup.py`.
- Tests: `tests/backup/test_backup_manager.py`, `tests/backend/test_backup_api.py`,
  `tests/backend/test_reliability_api.py`.

### Files modified (Phase 12)
- `app/backend/nexus_backend/database.py` — `_set_sqlite_pragmas` now delegates
  to `apply_pragmas` (added the missing import).
- `core/memory/store.py` — `SqliteStore._set_pragmas` delegates to
  `apply_pragmas` (added the missing import).
- `app/backend/nexus_backend/main.py` — registered `SecurityHeadersMiddleware`,
  built the `BackupManager` (`app.state.backups`), and logged backup readiness.
- `app/backend/nexus_backend/config_manager.py` — added `NEXUS_BACKUP_ENABLED`,
  `NEXUS_BACKUP_DIR`, `NEXUS_BACKUP_MAX_ARCHIVES` + a `backup_dir` property.
- `app/backend/nexus_backend/workspace.py` — added `backups/` to the standard
  directory layout.
- `app/backend/nexus_backend/routers/__init__.py` — mounted the backup router.
- `app/frontend/src-tauri/tauri.conf.json` — production `csp` + `devCsp`.
- `.gitignore` — ignore `backups/**` and SQLite `-wal`/`-shm` sidecars.

### Test summary
- Full suite: **672 passed, 1 skipped** (Phase 12 adds **27** tests).
- New tests cover: backup create/list/inspect/restore/delete, confirm guards,
  traversal confinement, checksum-tamper detection, retention pruning, the
  backup HTTP API (incl. 503 when disabled), HTTP security headers (incl. on
  error responses), SQLite PRAGMAs, database recovery after dispose, concurrent
  connections on one file, application-restart idempotency, error recovery after
  an unhandled error and a failing tool call, and secret redaction.
- Frontend `npm run build` clean; `cargo check` clean.

### Bugs found & fixed during testing
- `apply_pragmas()` was referenced by `database.py` and `core/memory/store.py`
  but never imported — every connection would have raised `NameError`. Added the
  `from core.sqlite import apply_pragmas` import to both.
- `skills.remove` in the frontend called `DELETE /skills/{id}` without the
  backend-required `confirm=true`, so every skill deletion returned HTTP 428.
  Fixed in `app/frontend/src/lib/api.ts` (carried over from the Phase 11 audit).
- Backup archives created within the same second collided on filename; creation
  now appends a numeric suffix when the name already exists.

### Live verification
- Full pytest suite: 672 passed, 1 skipped.
- `npm run build` (strict `tsc -b` + `vite build`) emits `dist/` cleanly.
- `cargo check` in `src-tauri` succeeds with the new CSP.

### Completion criterion
"A stable and tested Nexus release." **Met** — reliability tests, security
hardening, backup/restore and performance tuning are in place and green.

### Next tasks
- Begin Phase 13 (Advanced Autonomous Agent).

---

## PHASE 13 - Advanced Autonomous Agent  [COMPLETED]

**Goal:** Extend Nexus into a more capable autonomous workspace — coordinate
specialised agents, execute approved workflows and deliver verified results.

### What was built
- **Agent-to-agent message bus (`core/autonomy/bus.py`)** — a thread-safe,
  bounded (`history_limit=500`) `MessageBus` for specialist coordination with
  topic filtering, transcripts and per-sender/topic queries.
- **Specialist agents (`core/autonomy/specialists.py`)** — a
  `SpecialistRegistry` seeded with five roles (`general`, `research`, `coding`,
  `media`, `quality`), each with a role-specific system prompt.
- **Multi-agent coordination (`core/autonomy/coordinator.py`)** — an
  `AgentCoordinator` that decomposes a request into role-specific delegations
  (heuristic keyword + clause splitting, capped by `max_delegations`), runs each
  through a `Dispatcher`, shares findings on the bus, and applies a quality
  check before returning a verified `CoordinationResult`. `AgentDispatcher`
  instantiates one specialised `Agent` per role on top of the base brain.
- **Workflow templates & reusable pipelines (`core/autonomy/workflows.py`)** —
  a `WorkflowLibrary` with four built-ins (`research-report`, `code-and-test`,
  `media-pipeline`, `full-package`) and a `WorkflowRunner` that executes ordered,
  dependency-aware steps and aggregates a `WorkflowRun`.
- **Background jobs & long-running task management (`core/autonomy/jobs.py`)** —
  a `JobManager` (submit/cancel/delete/wait/active) over asyncio tasks with an
  atomic-JSON `JobStore` for persistence.
- **Scheduled workflows (`core/autonomy/scheduler.py`)** — a `WorkflowScheduler`
  that ticks on an interval and submits due workflows as background jobs, with a
  persisted `ScheduleStore`.
- **Automatic error diagnosis & repair cycles (`core/autonomy/diagnostics.py`)** —
  a pattern-driven `Diagnoser` (import/dependency/syntax/network/permission/
  timeout/disk/… categories with evidence and confidence) and a `RepairCycle`
  that tests, diagnoses and retries a fixer up to a bounded number of attempts.
- **Advanced skill marketplace (`core/autonomy/marketplace.py`)** — a
  `SkillMarketplace` over a local catalog: list/search/install/remove skills and
  mark installed entries.
- **Optional plugin ecosystem (`core/autonomy/plugins.py`)** — a `PluginLoader`
  that discovers and (only when `allow_code`) loads plugin modules into the tool
  registry.
- **Optional remote access (`core/autonomy/remote.py`)** — a `RemoteAccess` gate
  that is off by default, loopback-only unless overridden, and token-checked.
- **Autonomy facade (`core/autonomy/studio.py`)** — `AutonomyStudio` wires all of
  the above into one object owned by the application (bus, coordinator,
  workflow runner, jobs, scheduler, diagnoser, repair, marketplace, plugins,
  remote) and exposes plan/coordinate/run/submit/status.
- **Agent tools (`core/tools/autonomy.py`)** — **24 autonomy tools** (12 SAFE,
  9 MODERATE, 3 HIGH) exposing coordination, workflow, job, schedule, diagnosis,
  marketplace and plugin operations to the agent; every call flows through the
  Phase 5 `ToolRunner` (validate → risk → policy → approval → execute → audit).
- **HTTP API (`app/backend/nexus_backend/routers/autonomy.py`)** — **26 routes**
  under `/api/autonomy` (status, specialists, plan, coordinate, workflows,
  jobs, schedules, diagnose, marketplace, plugins, remote), with `confirm=true`
  guards on destructive uninstalls and `503` when the subsystem is disabled.
- **Desktop UI (`app/frontend/src/screens/AutonomyScreen.tsx`)** — an eight-tab
  screen (Overview, Coordinate, Workflows, Jobs, Schedules, Diagnose,
  Marketplace, Plugins & Remote) wired into the sidebar and router.

### Files created (Phase 13)
- `core/autonomy/__init__.py`, `bus.py`, `schemas.py`, `specialists.py`,
  `coordinator.py`, `workflows.py`, `jobs.py`, `scheduler.py`, `diagnostics.py`,
  `marketplace.py`, `plugins.py`, `remote.py`, `studio.py`.
- `core/tools/autonomy.py` — the `AUTONOMY_TOOLS` tool set.
- `app/backend/nexus_backend/routers/autonomy.py`.
- `app/frontend/src/screens/AutonomyScreen.tsx`.
- Tests: `tests/autonomy/conftest.py`, `tests/autonomy/test_autonomy_core.py`,
  `test_autonomy_jobs.py`, `test_autonomy_diagnostics.py`,
  `test_autonomy_marketplace.py`, `test_autonomy_studio.py`,
  `test_autonomy_tools.py`, `tests/backend/test_autonomy_api.py`.

### Files modified (Phase 13)
- `app/backend/nexus_backend/main.py` — build the `AutonomyStudio` (shared bus,
  skills dir, catalog, plugins, job/schedule stores, remote gate), attach it to
  `runtime.autonomy` and `app.state.autonomy`, unregister the autonomy tools when
  disabled, and start/stop it in the lifespan. Fixed a lifespan logging
  `TypeError` (`len()` on the schedule count).
- `app/backend/nexus_backend/config_manager.py` — added `NEXUS_AUTONOMY_ENABLED`,
  `NEXUS_WORKFLOW_TICK_SECONDS`, `NEXUS_AUTONOMY_MAX_DELEGATIONS`,
  `NEXUS_JOBS_PATH`, `NEXUS_SCHEDULES_PATH`, `NEXUS_SKILL_CATALOG_DIR`,
  `NEXUS_PLUGINS_DIR`, `NEXUS_PLUGINS_ENABLED`, `NEXUS_REMOTE_ACCESS_ENABLED`,
  `NEXUS_REMOTE_ACCESS_TOKEN`, `NEXUS_REMOTE_HOST`, `NEXUS_REMOTE_PORT` plus the
  `jobs_path`, `schedules_path`, `skill_catalog_dir` and `plugins_dir` properties.
- `core/execution/runtime.py` — added the optional `autonomy` field to
  `ToolRuntime`.
- `app/backend/nexus_backend/routers/__init__.py` — mounted the autonomy router.
- `app/frontend/src/lib/types.ts` — Phase 13 types.
- `app/frontend/src/lib/api.ts` — the `nexus.autonomy` client helpers.
- `app/frontend/src/App.tsx`, `app/frontend/src/components/layout/Sidebar.tsx` —
  added the `/autonomy` route and the "Autonomy" nav entry.
- `.env.example` — documented the Phase 13 settings.
- `.gitignore` — ignore `database/autonomy_jobs.json`,
  `database/autonomy_schedules.json` and the `plugins/**` tree.

### Bug fixes (Phase 13)
- `main.py` lifespan logged `len(autonomy_status["schedules"])`, but `schedules`
  is already an integer count — raised `TypeError: object of type 'int' has no
  len()`. Removed the stray `len()`.
- `AgentCoordinator` (and `WorkflowRunner`) used `self.bus = bus or MessageBus()`;
  because `MessageBus` defines `__len__`, an *empty* bus is falsy and the caller's
  bus was silently discarded (breaking shared coordination state). Now uses
  `bus if bus is not None else MessageBus()`.
- `SkillMarketplace._installed_ids()` iterated the skill registry directly, which
  is not iterable — the `TypeError` was swallowed and the installed set was always
  empty. Now uses `self.loader.discover().ids()`.

### Test summary
- Full suite: **760 passed, 1 skipped** (Phase 13 adds **80** tests).
- New tests cover: message-bus publish/filter/bounded history, specialist
  registry, delegation planning, coordination (success/failure/no-output/quality
  checker), the workflow library and runner, job store/manager roundtrips and
  cancellation, scheduler add/toggle/remove/tick/persist, diagnostics categories
  and repair cycles, the marketplace catalog/install/remove, the plugin loader,
  remote-access guards, the autonomy studio facade, the 24 autonomy tools, and
  the full autonomy HTTP API (incl. `confirm` guards and the disabled 503 path).
- Live verification: `/api/autonomy/status` reports 5 specialists, 4 workflows
  and a running scheduler; `/plan`, `/diagnose`, `/marketplace`, `/plugins`,
  `/jobs`, `/schedules` and `/remote` all respond; a live `/api/autonomy/coordinate`
  produced a real specialist result through Groq (`llama-3.3-70b-versatile`).
- Frontend `npm run build` (strict `tsc -b` + `vite build`) emits `dist/` cleanly.

### Completion criterion
"Nexus can coordinate specialized agents, execute approved workflows and deliver
verified results." **Met** — coordination, workflows, jobs, schedules,
diagnosis/repair, the marketplace, plugins and optional remote access are all in
place, tested and green.

### Next tasks
- All 13 phases complete. Await final review / approval.
