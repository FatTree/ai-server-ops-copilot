# AI Server Ops Copilot

[![CI](https://github.com/FatTree/ai-server-ops-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/FatTree/ai-server-ops-copilot/actions/workflows/ci.yml)

An AI copilot for AI server rack bring-up. It tracks 20 racks (540 trays) through
cabling → firmware update → L10 → L11, finds what blocks each rack, and lets an
AI agent explain failures and **propose** firmware updates that a human must approve.

> Status: 🚧 Week 1 — spec and architecture. See [`docs/spec.md`](docs/spec.md).

## Why

On a rack bring-up floor, test engineers check BMCs one by one, look up error codes
in manuals, and match sensor data to docs by hand. This project puts the whole fleet
on one board and lets engineers ask *"Which racks are stuck, and why?"*

## Features (planned)

| Module | What it does |
|---|---|
| Redfish Simulator | Fake BMCs for 20 NVL72-style racks, with fault injection (NVLink, missing GPU, firmware mismatch, BMC unreachable) |
| Rack Progress Board | 20 racks × 4 steps at a glance (Nuxt 3) |
| Troubleshooting Agent | Tool-calling agent that reads Redfish data and docs, answers with sources |
| Human-in-the-loop firmware update | Agent proposes, a human approves, backend executes, full audit log |
| MCP Server | The same tools, usable from Claude Desktop / Cursor |
| Knowledge Base | RAG over troubleshooting guides built from public docs |

## Tech stack

Nuxt 3 · Vue 3 · TypeScript · Tailwind · FastAPI · PostgreSQL + pgvector · Ollama ·
MCP Python SDK · Docker Compose · GitHub Actions

## Data policy

All simulated data, error codes and documents come from public sources
(DMTF Redfish, NVIDIA public docs, OpenBMC) or are written from scratch.
No data from any employer is used.

## Repository layout

```
simulator/   Redfish BMC simulator (FastAPI)
backend/     API, rules, proposals, agent (FastAPI)
mcp_server/  MCP server exposing the agent tools
frontend/    Nuxt 3 dashboard
kb/          Knowledge-base documents (Markdown)
docs/        Spec, architecture, case study
```

## License

MIT
