"""BMC Detector (spec-v2 F2).

Each cycle: find nodes waiting at the BMC stage, ask the DHCP server (simulator)
which BMCs have an IP, probe those BMCs over Redfish at the same time, then let
the rule engine decide pass / wait / fail.

If the simulator itself cannot be reached, the cycle is skipped and nothing is
marked failed: "we can't see it" is not the same as "the machine is broken".
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..models import Node, Rack, Stage, StageStatus
from ..rules import bmc_result
from . import stages
from .settings import get_float

log = logging.getLogger(__name__)


@dataclass
class DetectionReport:
    skipped: bool = False
    passed: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    waiting: list[str] = field(default_factory=list)


async def _probe(sim: httpx.AsyncClient, node_id: str, sem: asyncio.Semaphore) -> bool:
    async with sem:
        try:
            r = await sim.get(f"/bmc/{node_id}/redfish/v1/Systems/1", timeout=5)
        except httpx.HTTPError:
            return False
        return r.status_code == 200


async def run_cycle(
    session: AsyncSession, sim: httpx.AsyncClient, now: datetime, concurrency: int = 50
) -> DetectionReport:
    report = DetectionReport()
    nodes = list(
        await session.scalars(
            select(Node).where(
                Node.current_stage == Stage.BMC,
                Node.stage_status.in_([StageStatus.RUNNING, StageStatus.FAILED]),
            )
        )
    )
    if not nodes:
        return report

    try:
        r = await sim.get("/sim/dhcp/leases", timeout=5)
        r.raise_for_status()
    except httpx.HTTPError as exc:
        log.warning("detector skipped: simulator unavailable (%s)", exc)
        report.skipped = True
        return report
    leases = {lease["node_id"]: lease["ip"] for lease in r.json()}

    sem = asyncio.Semaphore(concurrency)
    leased = [n for n in nodes if n.id in leases]
    answers = await asyncio.gather(*(_probe(sim, n.id, sem) for n in leased))
    reachable = {n.id for n, ok in zip(leased, answers, strict=True) if ok}

    timeout = await get_float(session, "bmc_detect_timeout_sec")
    touched_racks: set[str] = set()
    for node in nodes:
        result = bmc_result(
            reachable=node.id in reachable,
            checked_in_at=node.checked_in_at or now,
            now=now,
            timeout_sec=timeout,
        )
        if result is StageStatus.PASSED:
            node.bmc_ip = leases[node.id]
            node.bmc_seen_at = now
            recovered = node.stage_status is StageStatus.FAILED
            await stages.finish(session, node, result, now, "recovered" if recovered else f"ip {node.bmc_ip}")
            report.passed.append(node.id)
        elif result is StageStatus.FAILED and node.stage_status is StageStatus.RUNNING:
            await stages.finish(session, node, result, now, f"BMC did not get an IP within {timeout:.0f}s")
            report.failed.append(node.id)
        else:
            report.waiting.append(node.id)
            continue
        if node.rack_id:
            touched_racks.add(node.rack_id)

    if touched_racks:
        racks = await session.scalars(
            select(Rack).where(Rack.id.in_(touched_racks)).options(selectinload(Rack.nodes))
        )
        for rack in racks:
            stages.rollup_rack(rack)

    await session.commit()
    return report


async def detector_loop(
    sessionmaker, sim: httpx.AsyncClient, interval: float, concurrency: int, clock
) -> None:
    while True:
        try:
            async with sessionmaker() as session:
                await run_cycle(session, sim, clock(), concurrency)
        except Exception:  # keep the loop alive; one bad cycle must not stop monitoring
            log.exception("detector cycle failed")
        await asyncio.sleep(interval)
