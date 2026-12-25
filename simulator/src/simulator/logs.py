"""Log bundles produced after a test run. All text is invented, except the
NVIDIA Xid 79 meaning ("GPU has fallen off the bus"), which is public in
NVIDIA's Xid documentation."""

from __future__ import annotations

import json
from dataclasses import dataclass

from .clock import iso
from .fixtures import Level
from .state import DOWN_NVLINK_PORT, MISSING_GPU_INDEX, FaultType, RunStatus, SimState, TestRun

MANIFEST: dict[Level, list[str]] = {
    Level.L10: ["bmc_sel.log", "inventory.json", "gpu_diag.log", "test_summary.json"],
    Level.L11: ["bmc_sel.log", "inventory.json", "gpu_diag.log", "nvlink_status.log", "test_summary.json"],
}

# Files a LOG_INCOMPLETE fault drops from the bundle.
DROPPED_WHEN_INCOMPLETE = {"gpu_diag.log", "nvlink_status.log"}


@dataclass
class LogFile:
    name: str
    content: str

    @property
    def size(self) -> int:
        return len(self.content.encode())


def build_bundle(sim: SimState, run: TestRun) -> list[LogFile]:
    if run.status is RunStatus.RUNNING:
        raise ValueError("test still running")
    nid = run.node_id
    node = sim.nodes[nid]
    gpus = sim.gpu_indexes(nid)

    sel = "\n".join(f"{iso(e.created)} [{e.severity}] {e.message_id}: {e.message}" for e in sim.events[nid])
    inventory = json.dumps(
        {
            "node": nid,
            "serial": node.serial,
            "model": node.model,
            "firmware": node.firmware,
            "gpus": [f"GPU_{i}" for i in gpus],
        },
        indent=2,
    )

    diag = [f"{iso(run.started_at)} gpu_diag start node={nid}"]
    for i in range(4):
        diag.append(f"GPU_{i}: {'PASS' if i in gpus else 'NOT FOUND'}")
    if sim.has_fault(nid, FaultType.GPU_MISSING):
        diag.append(f"NVRM: Xid 79, GPU_{MISSING_GPU_INDEX} has fallen off the bus")

    files = {
        "bmc_sel.log": sel,
        "inventory.json": inventory,
        "gpu_diag.log": "\n".join(diag),
        "test_summary.json": json.dumps(
            {
                "node": nid,
                "level": run.level,
                "status": run.status,
                "items": {i.name: i.result for i in run.items},
                "failures": run.failures,
            },
            indent=2,
        ),
    }
    if run.level is Level.L11:
        lines = [f"{p}: {s}" for p, s in sim.nvlink_ports(nid) if s != "LinkUp" or p.endswith("Link0")]
        if sim.has_fault(nid, FaultType.NVLINK_DOWN):
            lines.append(f"ERROR {DOWN_NVLINK_PORT} training failed, link down")
        files["nvlink_status.log"] = "\n".join(lines)

    names = MANIFEST[run.level]
    if sim.has_fault(nid, FaultType.LOG_INCOMPLETE):
        names = [n for n in names if n not in DROPPED_WHEN_INCOMPLETE]
    return [LogFile(n, files[n]) for n in names]
