# Redfish Simulator

Fake BMCs for the demo fleet. Every value is invented (see `AGENTS.md` §5.1).

| Fleet | Size |
|---|---|
| L10 single nodes | 60 (`L10-0001` … `L10-0060`) |
| L11 racks | 10 × 18 compute nodes (`R01-N01` … `R10-N18`) |

## Run

```bash
uv venv .venv --python 3.12 && uv pip install -e "simulator[dev]"
.venv/bin/uvicorn simulator.app:app --app-dir simulator/src --host 127.0.0.1 --port 8001
```

Open http://127.0.0.1:8001/docs.

## Two APIs

**Redfish (per node)** — `/bmc/{node_id}/redfish/v1/...`, simplified from DMTF Redfish.
Returns `503 bmc_unavailable` until the BMC has power and an IP.

| Endpoint | Used for |
|---|---|
| `GET /Systems/1` | model, serial, health, GPU count |
| `GET /Systems/1/Processors` | GPU inventory (E3) |
| `GET /Systems/1/LogServices/EventLog/Entries` | event log |
| `GET /Fabrics/NVLink/Ports` | NVLink link status (E4, simplified) |
| `GET /UpdateService/FirmwareInventory` | BMC / BIOS / GPU versions |
| `POST /UpdateService/Actions/UpdateService.SimpleUpdate` | `{"ImageURI": "fw://GPU/96.00.A1"}` → 202 + task |
| `GET /TaskService/Tasks/{id}` | update progress (E2) |

**Control (`/sim`)** — stands in for the operator, DHCP, test harness and log collector.

| Endpoint | Used for |
|---|---|
| `POST /sim/nodes/{id}/power-on`, `POST /sim/racks/{rack}/power-on` | operator plugs in cables |
| `GET /sim/dhcp/leases` | which BMCs have an IP (E1) |
| `POST /sim/nodes/{id}/tests` `{"level": "L10"}` | start L10 / L11 |
| `GET /sim/nodes/{id}/tests/{level}`, `POST …/stop` | progress, stop |
| `GET /sim/nodes/{id}/logs/{level}` | log bundle + manifest (E5) |
| `POST /sim/faults`, `DELETE /sim/faults/{id}` | inject / clear faults |
| `GET/PUT /sim/config` | shorten timings for a demo |
| `POST /sim/reset` | back to the starting fleet |

## Faults

| Type | Spec | Effect |
|---|---|---|
| `bmc_no_ip` | E1 | BMC never gets a DHCP lease; Redfish returns 503 |
| `firmware_update_fail` | E2 | update task ends in `Exception`, version unchanged |
| `gpu_missing` | E3 | `GPU_2` disappears; L10 and L11 fail `gpu_inventory` |
| `nvlink_down` | E4 | `GPU1_Link5` is `LinkDown`; L11 fails `nvlink_topology` |
| `log_incomplete` | E5 | `gpu_diag.log` and `nvlink_status.log` missing from the bundle |

Seeded old firmware for the update demo: `L10-0005` (BMC), `L10-0012` (BIOS), `R03-N04/N09/N15` (GPU).

## Design notes

- Time comes from an injectable `Clock`; tests use `FakeClock` and never sleep.
- Boot, update and test progress are computed from elapsed time and settled on each request.
- The simulator only reports facts. Pass / Fail of a *stage* and log completeness are decided by the backend rule engine.
