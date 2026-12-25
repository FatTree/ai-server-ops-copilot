"""Demo projects and work orders (spec-v2 §4). Invented data only.

Node identity (serial, MAC, model, rack slot) is read from the simulator, which
stands in for the factory's MES. Work-order membership is defined here.
"""

from __future__ import annotations

from datetime import date

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import DEFAULT_SETTINGS
from .models import Level, Node, Project, Rack, Setting, WorkOrder

PROJECTS = [
    {"id": "PRJ-GB200", "name": "GB200 Demo", "platform": "GB200", "start_date": date(2026, 12, 1)},
    {"id": "PRJ-GB300", "name": "GB300 Demo", "platform": "GB300", "start_date": date(2026, 12, 15)},
]

# work order id -> (project, level, members). L10 members are node ids, L11 members are rack ids.
WORK_ORDERS: dict[str, tuple[str, Level, list[str]]] = {
    "L10-WO-0101": ("PRJ-GB200", Level.L10, [f"L10-{i:04d}" for i in range(1, 21)]),
    "L10-WO-0102": ("PRJ-GB200", Level.L10, [f"L10-{i:04d}" for i in range(21, 41)]),
    "L10-WO-0103": ("PRJ-GB300", Level.L10, [f"L10-{i:04d}" for i in range(41, 61)]),
    "L11-WO-0201": ("PRJ-GB200", Level.L11, [f"R{r:02d}" for r in range(1, 7)]),
    "L11-WO-0202": ("PRJ-GB300", Level.L11, [f"R{r:02d}" for r in range(7, 11)]),
}
DUE = {"L10-WO-0101": date(2027, 1, 8), "L10-WO-0102": date(2027, 1, 15), "L10-WO-0103": date(2027, 1, 22)}


async def seed_settings(session: AsyncSession) -> None:
    for key, value in DEFAULT_SETTINGS.items():
        if await session.get(Setting, key) is None:
            session.add(Setting(key=key, value=value))


async def seed(session: AsyncSession, sim: httpx.AsyncClient) -> bool:
    """Insert demo data if the DB is empty. Returns True when it seeded."""
    await seed_settings(session)
    if await session.scalar(select(func.count()).select_from(Project)):
        await session.commit()
        return False

    r = await sim.get("/sim/nodes")
    r.raise_for_status()
    sim_nodes = {n["id"]: n for n in r.json()}

    session.add_all([Project(**p) for p in PROJECTS])
    for wo_id, (project_id, level, members) in WORK_ORDERS.items():
        session.add(
            WorkOrder(
                id=wo_id,
                project_id=project_id,
                level=level,
                quantity=len(members),
                due_date=DUE.get(wo_id, date(2027, 1, 29)),
            )
        )
        for member in members:
            if level is Level.L10:
                session.add(_node(sim_nodes[member], work_order_id=wo_id))
            else:
                session.add(Rack(id=member, work_order_id=wo_id))
                for n in sim_nodes.values():
                    if n["rack_id"] == member:
                        session.add(_node(n, work_order_id=None))
    await session.commit()
    return True


def _node(n: dict, work_order_id: str | None) -> Node:
    return Node(
        id=n["id"],
        serial=n["serial"],
        mac=n["mac"],
        model=n["model"],
        level=Level(n["level"]),
        work_order_id=work_order_id,
        rack_id=n["rack_id"],
        slot=n["slot"],
    )
