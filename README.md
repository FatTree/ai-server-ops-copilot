# AI Server Test Monitor Platform

[![CI](https://github.com/FatTree/ai-server-ops-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/FatTree/ai-server-ops-copilot/actions/workflows/ci.yml)

A monitor for an AI server production line. It takes machines through **L10** (single
compute node) and **L11** (full rack of 18 compute nodes) testing, and uses an AI agent
to explain failures to line operators.

```
Check-in → BMC gets IP (auto-detect) → firmware install/update → L10 / L11 test → collect logs → done
```

> Status: 🚧 week 4 of 8. Simulator, backend (check-in + BMC detection) and MCP tools work.
> UI starts in week 5. Spec: [`docs/spec-v2.md`](docs/spec-v2.md) · Architecture: [`docs/architecture.md`](docs/architecture.md)

## Why

On the line, operators wait for every BMC to come up, update firmware, run tests and
dig through logs when something fails. This project puts every unit on one screen,
detects BMCs automatically, and gives operators a short *next step + reason* when a
stage fails, while managers get one report filtered by day, project or work order.

## What works today

| Part | What it does | Tests |
|---|---|---|
| [`simulator/`](simulator) | Fake Redfish BMCs: 60 L10 nodes, 10 L11 racks × 18; DHCP, firmware update tasks, L10/L11 tests, log bundles, 5 injectable faults | 30 |
| [`backend/`](backend) | Work orders, check-in, BMC detector (concurrent probes, 5-min timeout), rule engine, L10/L11 list APIs | 27 |
| [`mcp_server/`](mcp_server) | 4 read-only MCP tools for Claude Desktop / Cursor / the future agent | 7 |
| CI | Ruff, pytest on SQLite **and** PostgreSQL, Docker builds | — |

## Coming next

| Week | Feature |
|---|---|
| 4 | Firmware service: baseline compare, batch update, progress |
| 5 | Nuxt 3 UI: L10 / L11 lists, check-in, rack detail; test runner + log collection |
| 6 | AI log analysis, firmware *proposal* card with human approval |
| 7 | RAG over public docs, reports, history search, agent eval in CI |
| 8 | Copilot Q&A, agent run log, live demo |

## Design choices

- **Deterministic first.** Pass / Fail comes from a rule engine. The LLM only explains, and
  a verifier checks its answer against tool results.
- **AI can read and propose, never execute.** Firmware updates need a human click; there are
  no tools for power, reboot or test settings.
- **"Can't see it" ≠ "it's broken".** If the monitor loses the simulator, the detector skips
  the cycle instead of failing machines.
- **Everything is fake or public.** No employer data. Errors reference public NVIDIA / DMTF docs.

## Run it

```bash
docker compose up      # Postgres + simulator + backend → http://127.0.0.1:8000/docs
```

Without Docker:

```bash
uv venv .venv --python 3.12
uv pip install -e "simulator[dev]" -e "backend[dev]" -e "mcp_server[dev]"
.venv/bin/uvicorn simulator.app:app --app-dir simulator/src --port 8001 &
.venv/bin/uvicorn backend.app:app   --app-dir backend/src   --port 8000
```

## Stack

Nuxt 3 · Vue 3 · TypeScript · FastAPI · SQLAlchemy 2 · PostgreSQL + pgvector · MCP ·
Ollama · Docker Compose · GitHub Actions

Built with AI coding agents under the rules in [`AGENTS.md`](AGENTS.md).

## License

MIT
