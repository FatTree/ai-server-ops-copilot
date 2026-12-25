# AGENTS.md

Instructions for AI coding agents (Claude Code, Cursor, Codex, Kiro) working in this repo.
Humans: this is also the shortest accurate description of how the project is built.

## 1. What this project is

**AI Server Test Monitor Platform** — a portfolio project that simulates the monitor a
production line uses to take AI servers through L10 (single node) and L11 (full rack,
18 compute nodes) testing:

Check-in → BMC gets IP (auto-detect) → firmware install/update → L10 or L11 test → collect logs → done.

When a stage fails, logs are collected, an AI agent analyzes them, and the operator sees
a short "next step + reason". Managers see one report page filtered by date / project /
work order / level.

Source of truth (read before changing behavior):

| File | What it defines |
|---|---|
| `docs/spec-v2.md` | Product scope, flows, data model, priorities (P0/P1/P2) |
| `docs/architecture.md` | Components, data flow, firmware human-in-the-loop sequence |
| `docs/agent-workflow.md` | Orchestrator, verifier, retry, `agent_runs` |
| `docs/spec.md` | v1, superseded for scope; tech choices still valid |

If code and spec disagree, stop and report it. Do not silently "fix" the spec.

## 2. Repo layout

```
simulator/   Redfish BMC simulator (FastAPI) — fake DHCP, firmware, L10/L11 tests, fault injection
backend/     API, BMC detector, rule engine, firmware service, test runner, log collector, orchestrator
mcp_server/  MCP server exposing agent tools (read-only + propose-only)
frontend/    Nuxt 3 app
kb/          Knowledge-base Markdown (public sources only)
docs/        Specs and architecture
.github/     CI workflows
```

## 3. Stack

- Frontend: Nuxt 3, Vue 3 Composition API, TypeScript (strict), Tailwind, Pinia, ECharts
- Backend / simulator / MCP: Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, asyncio
- DB: PostgreSQL 16 + pgvector
- LLM: Ollama (`qwen2.5:14b`, embeddings `nomic-embed-text`) behind a provider interface
- Tools: MCP Python SDK
- Infra: Docker Compose, GitHub Actions, GHCR

Use only free, open-source dependencies. Ask before adding a new dependency.

## 4. Commands

> Filled in as each part lands. Keep this section accurate; CI runs the same commands.

| Task | Command |
|---|---|
| Python setup | `uv venv .venv --python 3.12 && uv pip install -e "simulator[dev]" -e "backend[dev]" -e "mcp_server[dev]"` |
| Run simulator | `.venv/bin/uvicorn simulator.app:app --app-dir simulator/src --host 127.0.0.1 --port 8001` |
| Run backend (SQLite) | `.venv/bin/uvicorn backend.app:app --app-dir backend/src --host 127.0.0.1 --port 8000` |
| Run everything | `docker compose up` (Postgres + simulator + backend) |
| Backend tests on Postgres | `TEST_DATABASE_URL=postgresql+asyncpg://... pytest backend/tests` |
| Python lint | `ruff check . && ruff format --check .` |
| Python tests | `pytest` |
| Frontend lint / types / tests | `cd frontend && npm run lint && npx nuxi typecheck && npm run test` |
| Run MCP server (stdio) | `BACKEND_URL=http://127.0.0.1:8000 .venv/bin/python -m ops_mcp` |
| Agent eval (mock LLM) | `pytest backend/tests/eval` |

## 5. Hard rules

### 5.1 Data policy
- Use only public sources (DMTF Redfish, NVIDIA public docs, OpenBMC) or invented data.
- Never add employer data: no real screenshots, error codes, hostnames, part numbers,
  customer names, internal tool names, or log samples.
- Serial numbers, IPs and MACs in fixtures are fake (e.g. `SN-DEMO-0001`, `10.0.0.0/8`).

### 5.2 AI safety boundary
- The agent can **read** and **propose**. It can never **execute** a change.
- Agent and MCP tools are read-only, plus `propose_firmware_update`, which only creates
  a pending proposal row.
- Firmware updates run only from `POST /api/proposals/{id}/approve`, called by a human
  from the UI. The approve endpoint must reject expired or already-used proposals.
- No tools for reboot, power, or test-setting changes. Do not add them.
- Every agent run writes to `agent_runs`; every approval or execution writes to `audit_log`.

### 5.3 Deterministic first
- Stage Pass / Fail is decided by the rule engine, never by the LLM.
- The LLM explains; the verifier checks that IDs, versions and counts in the answer match
  tool results. Failed verification → retry once → `needs_human`.

### 5.4 Secrets
- Secrets live in `.env` (git-ignored). Update `.env.example` when adding a variable.
- Never print secrets in logs or test output.

## 6. How to work on a task

1. Take **one** task with a clear scope (e.g. "simulator: Thermal endpoint + tests").
2. Read the matching spec section first. Quote the section in the PR description.
3. Write or update tests in the same change. No feature without a test.
4. Run lint and tests locally (section 4). All green before you say you are done.
5. Keep the diff small. No drive-by refactors or formatting of untouched files.
6. Open a PR to a feature branch. Never push to `main`. A human merges.
7. In the PR, list: what changed, how you verified it, anything left undone.

Do not claim success from reasoning alone. Show the command output that proves it.

## 7. Conventions

### Python
- Type hints everywhere; Pydantic models for API input/output.
- Async I/O for anything that talks to the simulator or DB.
- One router per resource under `backend/app/api/`.
- Test names: `test_<unit>_<behavior>`.

### Frontend
- `<script setup lang="ts">`, Composition API only.
- Data fetching in composables (`useXxx`), state in Pinia stores.
- Status colors and labels come from one shared map; do not hard-code per page.
- Operator-facing text is short, plain, at most 3 steps.

### API
- REST under `/api/`, JSON, snake_case fields.
- Live progress uses SSE.
- Errors: `{ "error": { "code": "...", "message": "..." } }`.

### Git
- Branch: `feat/<area>-<short>`, `fix/<area>-<short>`, `docs/<short>`.
- Commits: Conventional Commits (`feat(simulator): add thermal endpoint`).

## 8. Out of scope (do not build unless the spec changes)

Permission management UI, Slack/email notifications, MES integration, job scheduling,
NVLink Switch Tray views, multiple specialist agents.
