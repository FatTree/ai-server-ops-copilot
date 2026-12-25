"""Simulator control API (/sim/...). Not Redfish.

Stands in for things that happen outside a BMC: an operator plugging in
power, the DHCP server, the test harness, log collection, and fault
injection for demos.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field

from .clock import iso
from .deps import sim_state
from .fixtures import FIRMWARE_CATALOG, Level, Node
from .logs import MANIFEST, build_bundle
from .state import BadRequest, BmcState, FaultType, RunStatus, SimConfig, SimState, TestRun

router = APIRouter(prefix="/sim", tags=["sim-control"])


# ----- models ---------------------------------------------------------------


class NodeOut(BaseModel):
    id: str
    serial: str
    mac: str
    model: str
    level: Level
    rack_id: str | None
    slot: int | None
    bmc_state: BmcState
    ip: str | None
    firmware: dict[str, str]
    faults: list[FaultType]


class LeaseOut(BaseModel):
    node_id: str
    mac: str
    ip: str


class FaultIn(BaseModel):
    node_id: str
    type: FaultType


class FaultOut(BaseModel):
    node_id: str
    types: list[FaultType]


class TestStartIn(BaseModel):
    __test__ = False  # not a pytest test class

    level: Level


class TestItemOut(BaseModel):
    __test__ = False  # not a pytest test class

    name: str
    result: str
    detail: str


class TestRunOut(BaseModel):
    __test__ = False  # not a pytest test class

    node_id: str
    level: Level
    status: RunStatus
    started_at: str
    ended_at: str | None
    percent: int
    items: list[TestItemOut]
    failures: list[str]


class LogFileOut(BaseModel):
    name: str
    size: int
    content: str


class LogBundleOut(BaseModel):
    node_id: str
    level: Level
    manifest: list[str] = Field(description="Files a complete bundle contains")
    files: list[LogFileOut]


class ConfigIn(BaseModel):
    bmc_boot_seconds: float | None = Field(default=None, ge=0)
    firmware_update_seconds: float | None = Field(default=None, gt=0)
    l10_test_seconds: float | None = Field(default=None, gt=0)
    l11_test_seconds: float | None = Field(default=None, gt=0)


class ConfigOut(BaseModel):
    bmc_boot_seconds: float
    firmware_update_seconds: float
    l10_test_seconds: float
    l11_test_seconds: float


# ----- helpers --------------------------------------------------------------


def _node_out(sim: SimState, n: Node) -> NodeOut:
    state = sim.bmc_state(n)
    return NodeOut(
        id=n.id,
        serial=n.serial,
        mac=n.mac,
        model=n.model,
        level=n.level,
        rack_id=n.rack_id,
        slot=n.slot,
        bmc_state=state,
        ip=n.ip if state is BmcState.READY else None,
        firmware=dict(n.firmware),
        faults=sorted(sim.faults.get(n.id, set())),
    )


def _run_out(sim: SimState, r: TestRun) -> TestRunOut:
    elapsed = (r.ended_at or sim.clock.now()) - r.started_at
    percent = 100 if r.status is not RunStatus.RUNNING else min(99, int(elapsed / r.duration * 100))
    return TestRunOut(
        node_id=r.node_id,
        level=r.level,
        status=r.status,
        started_at=iso(r.started_at),
        ended_at=iso(r.ended_at) if r.ended_at else None,
        percent=percent,
        items=[TestItemOut(name=i.name, result=i.result, detail=i.detail) for i in r.items],
        failures=list(r.failures),
    )


def _config_out(c: SimConfig) -> ConfigOut:
    return ConfigOut(**vars(c))


# ----- routes ---------------------------------------------------------------


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/nodes")
async def list_nodes(
    level: Level | None = None,
    rack_id: str | None = None,
    sim: SimState = Depends(sim_state),
) -> list[NodeOut]:
    nodes = [
        n
        for n in sim.nodes.values()
        if (level is None or n.level is level) and (rack_id is None or n.rack_id == rack_id)
    ]
    return [_node_out(sim, n) for n in nodes]


@router.get("/nodes/{node_id}")
async def get_node(node_id: str, sim: SimState = Depends(sim_state)) -> NodeOut:
    return _node_out(sim, sim.node(node_id))


@router.post("/nodes/{node_id}/power-on")
async def power_on(node_id: str, sim: SimState = Depends(sim_state)) -> NodeOut:
    return _node_out(sim, sim.power_on(node_id))


@router.post("/nodes/{node_id}/power-off")
async def power_off(node_id: str, sim: SimState = Depends(sim_state)) -> NodeOut:
    return _node_out(sim, sim.power_off(node_id))


@router.post("/racks/{rack_id}/power-on")
async def power_on_rack(rack_id: str, sim: SimState = Depends(sim_state)) -> list[NodeOut]:
    return [_node_out(sim, sim.power_on(n.id)) for n in sim.rack_nodes(rack_id)]


@router.get("/dhcp/leases")
async def dhcp_leases(sim: SimState = Depends(sim_state)) -> list[LeaseOut]:
    return [LeaseOut(node_id=n.id, mac=n.mac, ip=n.ip) for n in sim.leases()]


@router.get("/firmware/catalog")
async def firmware_catalog() -> dict[str, list[str]]:
    return FIRMWARE_CATALOG


@router.post("/nodes/{node_id}/tests", status_code=status.HTTP_202_ACCEPTED)
async def start_test(node_id: str, body: TestStartIn, sim: SimState = Depends(sim_state)) -> TestRunOut:
    return _run_out(sim, sim.start_test(node_id, body.level))


@router.get("/nodes/{node_id}/tests/{level}")
async def get_test(node_id: str, level: Level, sim: SimState = Depends(sim_state)) -> TestRunOut:
    return _run_out(sim, sim.test(node_id, level))


@router.post("/nodes/{node_id}/tests/{level}/stop")
async def stop_test(node_id: str, level: Level, sim: SimState = Depends(sim_state)) -> TestRunOut:
    return _run_out(sim, sim.stop_test(node_id, level))


@router.get("/nodes/{node_id}/logs/{level}")
async def get_logs(node_id: str, level: Level, sim: SimState = Depends(sim_state)) -> LogBundleOut:
    run = sim.test(node_id, level)
    if run.status is RunStatus.RUNNING:
        raise BadRequest(f"{level} test on {node_id} is still running")
    files = build_bundle(sim, run)
    return LogBundleOut(
        node_id=node_id,
        level=level,
        manifest=MANIFEST[level],
        files=[LogFileOut(name=f.name, size=f.size, content=f.content) for f in files],
    )


@router.get("/faults")
async def list_faults(sim: SimState = Depends(sim_state)) -> list[FaultOut]:
    return [FaultOut(node_id=nid, types=sorted(t)) for nid, t in sim.faults.items() if t]


@router.post("/faults", status_code=status.HTTP_201_CREATED)
async def inject_fault(body: FaultIn, sim: SimState = Depends(sim_state)) -> FaultOut:
    sim.inject(body.node_id, body.type)
    return FaultOut(node_id=body.node_id, types=sorted(sim.faults[body.node_id]))


@router.delete("/faults/{node_id}")
async def clear_fault(
    node_id: str,
    type: FaultType | None = Query(default=None, description="Omit to clear all faults on the node"),
    sim: SimState = Depends(sim_state),
) -> FaultOut:
    sim.clear(node_id, type)
    return FaultOut(node_id=node_id, types=sorted(sim.faults.get(node_id, set())))


@router.get("/config")
async def get_config(sim: SimState = Depends(sim_state)) -> ConfigOut:
    return _config_out(sim.config)


@router.put("/config")
async def update_config(body: ConfigIn, sim: SimState = Depends(sim_state)) -> ConfigOut:
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(sim.config, key, value)
    return _config_out(sim.config)


@router.post("/reset")
async def reset(request: Request) -> dict[str, str]:
    request.app.state.sim.reset()
    return {"status": "reset"}
