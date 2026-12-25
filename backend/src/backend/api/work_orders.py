from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..deps import db_session
from ..models import Level, Node, Project, Rack, WorkOrder
from ..schemas import ProjectOut, WorkOrderOut

router = APIRouter(prefix="/api", tags=["work-orders"])


@router.get("/projects")
async def list_projects(session: AsyncSession = Depends(db_session)) -> list[ProjectOut]:
    rows = await session.scalars(select(Project).order_by(Project.id))
    return [ProjectOut.model_validate(p) for p in rows]


@router.get("/work-orders")
async def list_work_orders(
    level: Level | None = None,
    project_id: str | None = None,
    session: AsyncSession = Depends(db_session),
) -> list[WorkOrderOut]:
    q = select(WorkOrder).order_by(WorkOrder.id)
    if level:
        q = q.where(WorkOrder.level == level)
    if project_id:
        q = q.where(WorkOrder.project_id == project_id)

    node_counts = dict(
        (
            await session.execute(
                select(Node.work_order_id, func.count())
                .where(Node.checked_in_at.is_not(None), Node.work_order_id.is_not(None))
                .group_by(Node.work_order_id)
            )
        ).all()
    )
    rack_counts = dict(
        (
            await session.execute(
                select(Rack.work_order_id, func.count())
                .where(Rack.checked_in_at.is_not(None))
                .group_by(Rack.work_order_id)
            )
        ).all()
    )
    out = []
    for wo in await session.scalars(q):
        item = WorkOrderOut.model_validate(wo)
        item.checked_in = (node_counts if wo.level is Level.L10 else rack_counts).get(wo.id, 0)
        out.append(item)
    return out
