from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..deps import db_session
from ..errors import NotFound
from ..models import Rack
from ..schemas import NodeOut, RackDetailOut, RackOut, StatusCounts

router = APIRouter(prefix="/api/l11", tags=["racks"])


def _rack_out(rack: Rack) -> RackOut:
    counts = StatusCounts()
    for n in rack.nodes:
        if n.current_stage is rack.current_stage:
            setattr(counts, n.stage_status.value, getattr(counts, n.stage_status.value) + 1)
    return RackOut(
        id=rack.id,
        work_order_id=rack.work_order_id,
        checked_in_at=rack.checked_in_at,
        current_stage=rack.current_stage,
        stage_status=rack.stage_status,
        node_count=len(rack.nodes),
        nodes_at_stage=counts,
    )


@router.get("/racks")
async def list_racks(
    work_order_id: str | None = None, session: AsyncSession = Depends(db_session)
) -> list[RackOut]:
    q = select(Rack).options(selectinload(Rack.nodes)).order_by(Rack.id)
    if work_order_id:
        q = q.where(Rack.work_order_id == work_order_id)
    return [_rack_out(r) for r in await session.scalars(q)]


@router.get("/racks/{rack_id}")
async def get_rack(rack_id: str, session: AsyncSession = Depends(db_session)) -> RackDetailOut:
    rack = await session.scalar(select(Rack).where(Rack.id == rack_id).options(selectinload(Rack.nodes)))
    if rack is None:
        raise NotFound(f"rack {rack_id} not found")
    return RackDetailOut(
        **_rack_out(rack).model_dump(),
        nodes=[NodeOut.model_validate(n) for n in rack.nodes],
    )
