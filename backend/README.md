# Backend

FastAPI + SQLAlchemy 2 (async). PostgreSQL in Docker / CI, SQLite for quick local runs and default tests.

## Run (two terminals)

```bash
.venv/bin/uvicorn simulator.app:app --app-dir simulator/src --host 127.0.0.1 --port 8001
.venv/bin/uvicorn backend.app:app   --app-dir backend/src   --host 127.0.0.1 --port 8000
```

API docs: http://127.0.0.1:8000/docs. On first start the backend seeds demo projects and
work orders, reading node identity from the simulator.

## What W3 covers

| Piece | Where |
|---|---|
| Tables: projects, work_orders, racks, nodes, stage_runs, settings | `models.py` |
| Demo data: 2 projects, 3 L10 work orders (60 nodes), 2 L11 work orders (10 racks) | `seed.py` |
| `POST /api/checkin` (L10: work order + serial; L11: work order + rack) | `services/checkin.py` |
| BMC Detector: DHCP leases + concurrent Redfish probe, every 10 s | `services/detector.py` |
| Rule engine: BMC pass / wait / fail, rack roll-up | `rules.py` |
| Lists: `/api/work-orders`, `/api/l10/nodes`, `/api/l11/racks`, `/api/nodes/{id}` | `api/` |
| Settings: `bmc_detect_timeout_sec` (default 300) | `api/system.py` |

## Rules worth knowing

- Pass / Fail is decided in `rules.py`, never by an LLM.
- A BMC that misses the timeout is marked failed, but keeps being checked; if it comes up
  later (cable re-seated), the node passes and the history shows `failed → passed`.
- If the simulator itself is unreachable, the detector skips the cycle and fails nothing.
- A rack sits at its slowest node's stage; one failed node makes the rack show failed.
