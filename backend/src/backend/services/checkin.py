"""Check-in (spec-v2 §9): operator picks a work order and enters a serial (L10)
or a rack id (L11). The nodes then wait for their BMC to come up."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..errors import BadRequest, Conflict, NotFound
from ..models import Level, Node, Rack, Stage, WorkOrder
from . import stages


async def check_in(
    session: AsyncSession, *, level: Level, work_order_id: str, target: str, now: datetime
) -> tuple[list[str], int]:
    """Returns (checked-in node ids, units still waiting for check-in in the work order)."""
    wo = await session.get(WorkOrder, work_order_id)
    if wo is None:
        raise NotFound(f"work order {work_order_id} not found")
    if wo.level is not level:
        raise BadRequest(f"{work_order_id} is an {wo.level} work order, not {level}")

    if level is Level.L10:
        node = await session.scalar(select(Node).where(Node.serial == target))
        if node is None or node.work_order_id != wo.id:
            raise BadRequest(f"serial {target} is not part of {work_order_id}")
        if node.checked_in_at is not None:
            raise Conflict(f"serial {target} is already checked in")
        nodes = [node]
    else:
        rack = await session.scalar(select(Rack).where(Rack.id == target).options(selectinload(Rack.nodes)))
        if rack is None or rack.work_order_id != wo.id:
            raise BadRequest(f"rack {target} is not part of {work_order_id}")
        if rack.checked_in_at is not None:
            raise Conflict(f"rack {target} is already checked in")
        rack.checked_in_at = now
        nodes = list(rack.nodes)

    for node in nodes:
        node.checked_in_at = now
        stages.record_instant(session, node, Stage.CHECKIN, now)
        stages.start(session, node, Stage.BMC, now)
    if level is Level.L11:
        stages.rollup_rack(rack)

    await session.flush()
    remaining = await _remaining(session, wo)
    await session.commit()
    return [n.id for n in nodes], remaining


async def _remaining(session: AsyncSession, wo: WorkOrder) -> int:
    if wo.level is Level.L10:
        q = select(func.count()).select_from(Node).where(Node.work_order_id == wo.id)
        q = q.where(Node.checked_in_at.is_(None))
    else:
        q = select(func.count()).select_from(Rack).where(Rack.work_order_id == wo.id)
        q = q.where(Rack.checked_in_at.is_(None))
    return int(await session.scalar(q) or 0)
