# Nexus — Personal AI Agent

**A modular, local-first, approval-based personal AI agent for Windows 11.**

Nexus reasons, plans, uses tools and skills, creates media and documents, and
operates with explicit user approval before any sensitive action.

[![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-18-61DAFB?logo=react&logoColor=black)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![Vite](https://img.shields.io/badge/Vite-6-646CFF?logo=vite&logoColor=white)](https://vitejs.dev/)
[![Tauri](https://img.shields.io/badge/Tauri-2-24C8DB?logo=tauri&logoColor=white)](https://tauri.app/)
[![Tests](https://img.shields.io/badge/tests-760%2B%20passing-brightgreen)](#-testing)
[![Status](https://img.shields.io/badge/status-all%2013%20phases%20complete-success)](#-roadmap)

---

## Table of Contents

- [Overview](#-overview)
- [Features](#-features)
- [Architecture](#-architecture)
- [Tech Stack](#-tech-stack)
- [Quick Start](#-quick-start)
- [Configuration](#-configuration)
- [Project Structure](#-project-structure)
- [HTTP API](#-http-api)
- [Testing](#-testing)
- [Security & Privacy](#-security--privacy)
- [Roadmap](#-roadmap)
- [License](#-license)

---

## Overview

Nexus is a desktop AI workspace inspired by Claude Desktop, OpenCode and modern
autonomous agent systems. It is **local-first** (all logic, storage and execution
happen on your machine) and **approval-based** (risky actions wait for your
consent). The heavy lifting lives in a Python backend; a React + Tauri shell is
the thin, reactive client.

```text
+-------------------------------------------------------------+
|  Tauri 2 desktop shell  (React + TypeScript frontend)       |
|  Chat | Projects | Studios | Autonomy | Files | Logs        |
+---------------------------+---------------------------------+
                            | HTTP / SSE  (localhost)
                            v
+-------------------------------------------------------------+
|  FastAPI backend  (Python)                                  |
|                                                             |
|   core/agent   core/planner   core/executor   core/llm      |
|   core/tools   core/permissions   core/memory   core/…      |
|                                                             |
|   media | images | documents | automation | backup | autonomy|
+---------------------------+---------------------------------+
                            |
        +-------------------+-------------------+
        v                   v                   v
     SQLite            Cloud AI            Local tools
   (memory, WAL)      providers           Ollama, FFmpeg,
                                          Playwright, …
```

---

## Features

### Core
- **Natural-language agent** with planning, tool selection, execution and a
  self-verification pass.
- **122 built-in tools** routed through a single `ToolRunner`
  (validate → risk-score → policy → approval → execute → audit).
- **Skills system** — `SKILL.md`-based capability packages with dependency and
  version handling.
- **Permission engine** — `SAFE` / `MODERATE` / `HIGH` risk tiers, a guarded
  policy, approvals, timeouts and a full audit trail.

### Providers
- Unified provider manager: **Groq**, **OpenRouter**, **Ollama** (local),
  **FreeLLM** and any **custom OpenAI-compatible** endpoint.
- Per-task model routing (general / fast / reasoning / coding).
- Hot-swap providers and models without restarting; encrypted key storage.

### Studios
| Studio | What it does | Powered by |
|---|---|---|
| **Media Studio** | Video editing, rendering, subtitles, TTS, storyboards | FFmpeg, MoviePy, edge-tts |
| **Image Studio** | Image generation & editing (profiles, backgrounds, ops) | Pillow, NumPy, OpenCV |
| **Document Studio** | Create/convert/verify PDF, DOCX, XLSX, PPTX, CSV, MD | python-docx, openpyxl, python-pptx, reportlab, pypdf |
| **Automation Studio** | Browser + desktop automation with a safety layer | Playwright, PyAutoGUI |
| **Memory Studio** | Long-term memory, projects, preferences, hybrid recall | SQLite |
| **Autonomy Studio** | Multi-agent coordination, workflows, scheduler, marketplace | Custom |

### Autonomy (Phase 13)
- **Multi-agent coordination** with 5 specialist roles — `general`, `research`,
  `coding`, `media`, `quality` — over a shared message bus.
- **Workflow library** with the built-ins `research-report`, `code-and-test`,
  `media-pipeline`, `full-package`.
- **Background jobs** + **interval scheduler** with persisted stores.
- **Automatic diagnosis** (9 error categories) and bounded **repair cycles**.
- **Skill marketplace**, optional **plugins** (off by default) and optional
  **remote access** (loopback-only, token-guarded, off by default).

---

## Tech Stack

| Layer | Technology |
|---|---|
| Desktop shell | Tauri 2 (Rust) |
| Frontend | React 18 + TypeScript 5.6 (Vite 6) |
| Backend | Python 3.13 + FastAPI |
| Agent engine | Custom orchestration |
| AI integration | OpenAI-compatible provider interface |
| Local AI | Ollama |
| Database | SQLite (SQLAlchemy 2.0, WAL mode) |
| Skills | `SKILL.md`-based architecture |
| Browser / desktop automation | Playwright + PyAutoGUI |
| Media | FFmpeg, MoviePy |
| Image | Pillow, NumPy, OpenCV |
| Documents | python-docx, openpyxl, python-pptx, reportlab, pypdf |
| Packaging | Tauri Windows installer |

---

## Quick Start

### Prerequisites
- **Windows 11**
- **Python 3.13**
- **Node.js 18+**
- Optional: **FFmpeg** on `PATH`, a running **Ollama** service

### One-click launch

Double-click the launcher in the project root:

```bat
start-nexus.bat
```

It will:
1. Redirect heavy caches (pip / npm / cargo / HF / Ollama) to the `D:` drive.
2. Create `.env` from `.env.example` on first run.
3. Install frontend dependencies on first run.
4. Start the backend on `http://127.0.0.1:8765` and the frontend on
   `http://localhost:1420`.
5. Open the interface in your default browser.

> Close the **Nexus Backend** and **Nexus Frontend** windows to stop the app.

### Manual setup

```powershell
# 1) Backend
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r app\backend\requirements.txt

# 2) Frontend
cd app\frontend
npm install

# 3) Run (two terminals)
cd D:\YT_Shorts\Nexus
.venv\Scripts\python.exe -m uvicorn nexus_backend.main:app --app-dir app\backend --host 127.0.0.1 --port 8765

cd D:\YT_Shorts\Nexus\app\frontend
npm run dev
```

Then open <http://localhost:1420>.

---

## Configuration

All configuration is environment-driven. Copy `.env.example` → `.env` and edit it.
The `.env` file is **git-ignored** and must never be committed.

| Variable | Purpose | Default |
|---|---|---|
| `NEXUS_HOST` / `NEXUS_PORT` | Backend bind address | `127.0.0.1` / `8765` |
| `GROQ_API_KEY` / `OPENROUTER_API_KEY` | Cloud provider keys | — |
| `FREELM_API_KEY` / `CUSTOM_API_KEY` | Optional providers | — |
| `OLLAMA_API_BASE` | Local model endpoint | `http://127.0.0.1:11434` |
| `NEXUS_PERMISSION_MODE` | `guard` / `ask` / `auto` / `read_only` / `deny` | `guard` |
| `NEXUS_PERMISSION_AUTO_APPROVE_MAX` | Highest auto-approved risk | `MODERATE` |
| `NEXUS_MEDIA_ENABLED` | Media studio master switch | `true` |
| `NEXUS_IMAGE_ENABLED` | Image studio master switch | `true` |
| `NEXUS_DOCUMENT_ENABLED` | Document studio master switch | `true` |
| `NEXUS_MEMORY_ENABLED` | Memory studio master switch | `true` |
| `NEXUS_BACKUP_ENABLED` | Backup/restore subsystem | `true` |
| `NEXUS_AUTONOMY_ENABLED` | Autonomous agent subsystem | `true` |
| `NEXUS_PLUGINS_ENABLED` | Load executable plugins (**off by default**) | `false` |
| `NEXUS_REMOTE_ACCESS_ENABLED` | Remote access (**off by default**) | `false` |

See [`.env.example`](./.env.example) for the complete annotated list.

---

## Project Structure

```text
Nexus/
├── app/
│   ├── backend/       FastAPI app  (nexus_backend/ + routers/)
│   ├── frontend/      React + Vite UI (screens/, components/, lib/)
│   └── desktop/       Tauri 2 shell
├── core/              agent · planner · executor · llm · tools · permissions
│                      execution · media · images · documents · automation
│                      memory · backup · security · autonomy
├── integrations/      providers · media · browser · external-apps
├── skills/            modular SKILL.md capability packages
├── tools/             ffmpeg · scripts · workers
├── projects/          user projects (data)
├── outputs/           videos · images · audio · documents · presentations · code
├── models/            local model storage (Ollama blobs, etc.)
├── database/          SQLite files
├── config/            non-secret configuration
├── logs/              runtime logs
├── tests/             automated tests (mirrors core/)
├── docs/              architecture · changelog · progress · roadmap
├── scripts/           developer helper scripts (env.ps1)
└── start-nexus.bat    one-click launcher
```

---

## HTTP API

The backend exposes a versioned REST + SSE API under `/api`:

| Group | Prefix | Highlights |
|---|---|---|
| Health | `/api/health` | liveness + `/full` detailed status |
| Chat | `/api/chat` | `POST /chat`, `POST /chat/stream` (SSE) |
| Agent | `/api/agent` | `POST /run`, `POST /stream`, `POST /runs/{id}/cancel` |
| Tools | `/api/tools` | list & `POST /{name}/run` |
| Permissions | `/api/permissions` | state, approvals, history, audit |
| Providers | `/api/providers` | keys, models, defaults, per-task routing |
| Skills | `/api/skills` | list, inspect, test, remove |
| Memory | `/api/memory` | projects, preferences, recall, context |
| Media / Images / Documents | `/api/media` `/api/images` `/api/documents` | status, profiles, inspect |
| Automation | `/api/automation` | browser/desktop actions |
| Backup | `/api/backup` | create, restore, list, delete |
| Autonomy | `/api/autonomy` | status, plan, coordinate, workflows, jobs, schedules, diagnose, marketplace |

Interactive OpenAPI docs are served at `http://127.0.0.1:8765/docs`.

---

## Testing

```powershell
. .\scripts\env.ps1
.\.venv\Scripts\python.exe -m pytest
```

The suite covers every phase (0–13) — agent, tools, permissions, studios,
memory, backup, security and the autonomy subsystem — **760+ tests**.

```powershell
# Frontend
cd app\frontend
npm run build      # tsc -b && vite build
```

---

## Security & Privacy

- **Local-first**: code, data and models stay on your machine; the frontend is a
  thin client over a loopback-only backend.
- **Approval-first**: every risky tool call passes through the permission engine
  and can require explicit consent; decisions are audited.
- **Encrypted secrets**: provider keys set via the UI/API are encrypted before
  being written to the git-ignored `.env` (see `core/security/cipher.py`).
- **Disabled by default**: executable plugins and remote access are off unless
  you turn them on; skill code execution requires an explicit opt-in.
- **Never committed**: `.env`, `*.key`, database files, logs, backups, models,
  installed plugins and user outputs are all excluded via `.gitignore`.

> If you fork this project, keep the `.env` file private and rotate any key that
> is ever exposed.

---

## Roadmap

All **13 phases** are complete:

| # | Phase | Status |
|---|---|---|
| 0 | Foundation & environment | Done |
| 1 | Backend core & API | Done |
| 2 | LLM engine & providers | Done |
| 3 | Agent brain & planner | Done |
| 4 | Skills system | Done |
| 5 | Tools, permissions & execution | Done |
| 6 | Media studio | Done |
| 7 | Image studio | Done |
| 8 | Automation studio | Done |
| 9 | Document studio | Done |
| 10 | Memory studio | Done |
| 11 | Desktop interface | Done |
| 12 | Testing, security & optimization | Done |
| 13 | Advanced autonomous agent | Done |

See [`docs/`](./docs) for the full roadmap, architecture and changelog.

---

## License

Released under the **MIT License** — free to use, modify and distribute, with
attribution. Adapt the terms to fit your own distribution.

---

<p align="center"><sub>Built with a Python brain and a React face.</sub></p>
