"""Per-node Redfish BMC endpoints, simplified from the public DMTF Redfish schema.

Each simulated node has its own BMC, mounted at /bmc/{node_id}/redfish/v1.
Responses are plain dicts because Redfish keys ("@odata.id") are not Python names.
NVLink ports live under a simplified /Fabrics/NVLink/Ports collection.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel, Field

from .clock import iso
from .deps import sim_state
from .fixtures import COMPONENTS
from .state import NotFound, SimState, UpdateTask

router = APIRouter(prefix="/bmc/{node_id}/redfish/v1", tags=["redfish"])


def _root(node_id: str) -> str:
    return f"/bmc/{node_id}/redfish/v1"


def _members(base: str, ids: list[str]) -> dict[str, Any]:
    return {"Members@odata.count": len(ids), "Members": [{"@odata.id": f"{base}/{i}"} for i in ids]}


class SimpleUpdateIn(BaseModel):
    image_uri: str = Field(alias="ImageURI", examples=["fw://BMC/1.6.0"])


@router.get("")
async def service_root(node_id: str, sim: SimState = Depends(sim_state)) -> dict[str, Any]:
    sim.require_bmc(node_id)
    r = _root(node_id)
    return {
        "@odata.id": r,
        "Id": "RootService",
        "RedfishVersion": "1.17.0",
        "Systems": {"@odata.id": f"{r}/Systems"},
        "UpdateService": {"@odata.id": f"{r}/UpdateService"},
        "TaskService": {"@odata.id": f"{r}/TaskService"},
        "Fabrics": {"@odata.id": f"{r}/Fabrics"},
    }


@router.get("/Systems")
async def systems(node_id: str, sim: SimState = Depends(sim_state)) -> dict[str, Any]:
    sim.require_bmc(node_id)
    return {"@odata.id": f"{_root(node_id)}/Systems", **_members(f"{_root(node_id)}/Systems", ["1"])}


@router.get("/Systems/1")
async def system(node_id: str, sim: SimState = Depends(sim_state)) -> dict[str, Any]:
    node = sim.require_bmc(node_id)
    base = f"{_root(node_id)}/Systems/1"
    return {
        "@odata.id": base,
        "Id": "1",
        "Name": node.id,
        "Model": node.model,
        "SerialNumber": node.serial,
        "PowerState": "On",
        "Status": {"State": "Enabled", "Health": sim.health(node_id)},
        "ProcessorSummary": {"Count": len(sim.gpu_indexes(node_id))},
        "Processors": {"@odata.id": f"{base}/Processors"},
        "LogServices": {"@odata.id": f"{base}/LogServices"},
        "Oem": {"Sim": {"RackId": node.rack_id, "Slot": node.slot, "Level": node.level}},
    }


@router.get("/Systems/1/Processors")
async def processors(node_id: str, sim: SimState = Depends(sim_state)) -> dict[str, Any]:
    sim.require_bmc(node_id)
    base = f"{_root(node_id)}/Systems/1/Processors"
    ids = [f"GPU_{i}" for i in sim.gpu_indexes(node_id)]
    return {"@odata.id": base, **_members(base, ids)}


@router.get("/Systems/1/Processors/{gpu_id}")
async def processor(node_id: str, gpu_id: str, sim: SimState = Depends(sim_state)) -> dict[str, Any]:
    sim.require_bmc(node_id)
    present = {f"GPU_{i}" for i in sim.gpu_indexes(node_id)}
    if gpu_id not in present:
        raise NotFound(f"{gpu_id} not present on {node_id}")
    return {
        "@odata.id": f"{_root(node_id)}/Systems/1/Processors/{gpu_id}",
        "Id": gpu_id,
        "ProcessorType": "GPU",
        "Status": {"State": "Enabled", "Health": "OK"},
    }


@router.get("/Systems/1/LogServices/EventLog/Entries")
async def event_log(node_id: str, sim: SimState = Depends(sim_state)) -> dict[str, Any]:
    sim.require_bmc(node_id)
    base = f"{_root(node_id)}/Systems/1/LogServices/EventLog/Entries"
    entries = [
        {
            "@odata.id": f"{base}/{e.id}",
            "Id": str(e.id),
            "Created": iso(e.created),
            "Severity": e.severity,
            "MessageId": e.message_id,
            "Message": e.message,
        }
        for e in sim.events[node_id]
    ]
    return {"@odata.id": base, "Members@odata.count": len(entries), "Members": entries}


@router.get("/Fabrics/NVLink/Ports")
async def nvlink_ports(node_id: str, sim: SimState = Depends(sim_state)) -> dict[str, Any]:
    sim.require_bmc(node_id)
    base = f"{_root(node_id)}/Fabrics/NVLink/Ports"
    ports = [{"@odata.id": f"{base}/{p}", "Id": p, "LinkStatus": s} for p, s in sim.nvlink_ports(node_id)]
    return {"@odata.id": base, "Members@odata.count": len(ports), "Members": ports}


@router.get("/UpdateService")
async def update_service(node_id: str, sim: SimState = Depends(sim_state)) -> dict[str, Any]:
    sim.require_bmc(node_id)
    base = f"{_root(node_id)}/UpdateService"
    return {
        "@odata.id": base,
        "FirmwareInventory": {"@odata.id": f"{base}/FirmwareInventory"},
        "Actions": {"#UpdateService.SimpleUpdate": {"target": f"{base}/Actions/UpdateService.SimpleUpdate"}},
    }


@router.get("/UpdateService/FirmwareInventory")
async def firmware_inventory(node_id: str, sim: SimState = Depends(sim_state)) -> dict[str, Any]:
    node = sim.require_bmc(node_id)
    base = f"{_root(node_id)}/UpdateService/FirmwareInventory"
    items = [{"@odata.id": f"{base}/{c}", "Id": c, "Version": node.firmware[c]} for c in COMPONENTS]
    return {"@odata.id": base, "Members@odata.count": len(items), "Members": items}


@router.post("/UpdateService/Actions/UpdateService.SimpleUpdate", status_code=status.HTTP_202_ACCEPTED)
async def simple_update(
    node_id: str, body: SimpleUpdateIn, response: Response, sim: SimState = Depends(sim_state)
) -> dict[str, Any]:
    task = sim.start_update(node_id, body.image_uri)
    response.headers["Location"] = _task_url(task)
    return _task(sim, task)


@router.get("/TaskService/Tasks/{task_id}")
async def task(node_id: str, task_id: int, sim: SimState = Depends(sim_state)) -> dict[str, Any]:
    sim.require_bmc(node_id)
    return _task(sim, sim.task(node_id, task_id))


def _task_url(t: UpdateTask) -> str:
    return f"{_root(t.node_id)}/TaskService/Tasks/{t.id}"


def _task(sim: SimState, t: UpdateTask) -> dict[str, Any]:
    elapsed = (t.ended_at or sim.clock.now()) - t.started_at
    percent = 100 if t.state != "Running" else min(99, int(elapsed / t.duration * 100))
    return {
        "@odata.id": _task_url(t),
        "Id": str(t.id),
        "TaskState": t.state,
        "PercentComplete": percent,
        "StartTime": iso(t.started_at),
        "EndTime": iso(t.ended_at) if t.ended_at else None,
        "Messages": [{"Message": t.message}],
        "Oem": {"Sim": {"Component": t.component, "FromVersion": t.from_version, "ToVersion": t.to_version}},
    }
