from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..deps import db_session
from ..errors import NotFound
from ..models import Level, Node, Stage, StageRun, StageStatus
from ..schemas import NodeDetailOut, NodeOut, StageRunOut

router = APIRouter(prefix="/api", tags=["nodes"])


@router.get("/l10/nodes")
async def list_l10_nodes(
    work_order_id: str | None = None,
    stage: Stage | None = None,
    status: StageStatus | None = None,
    checked_in: bool | None = None,
    session: AsyncSession = Depends(db_session),
) -> list[NodeOut]:
    q = select(Node).where(Node.level == Level.L10).order_by(Node.id)
    if work_order_id:
        q = q.where(Node.work_order_id == work_order_id)
    if stage:
        q = q.where(Node.current_stage == stage)
    if status:
        q = q.where(Node.stage_status == status)
    if checked_in is not None:
        q = q.where(Node.checked_in_at.is_not(None) if checked_in else Node.checked_in_at.is_(None))
    return [NodeOut.model_validate(n) for n in await session.scalars(q)]


@router.get("/nodes")
async def search_nodes(
    level: Level | None = None,
    serial: str | None = None,
    rack_id: str | None = None,
    stage: Stage | None = None,
    status: StageStatus | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    session: AsyncSession = Depends(db_session),
) -> list[NodeOut]:
    """Search nodes across L10 and L11 (e.g. every failed node)."""
    q = select(Node).order_by(Node.id).limit(limit)
    if level:
        q = q.where(Node.level == level)
    if serial:
        q = q.where(Node.serial == serial)
    if rack_id:
        q = q.where(Node.rack_id == rack_id)
    if stage:
        q = q.where(Node.current_stage == stage)
    if status:
        q = q.where(Node.stage_status == status)
    return [NodeOut.model_validate(n) for n in await session.scalars(q)]


@router.get("/nodes/{node_id}")
async def get_node(node_id: str, session: AsyncSession = Depends(db_session)) -> NodeDetailOut:
    node = await session.get(Node, node_id)
    if node is None:
        raise NotFound(f"node {node_id} not found")
    runs = await session.scalars(select(StageRun).where(StageRun.node_id == node_id).order_by(StageRun.id))
    return NodeDetailOut(
        **NodeOut.model_validate(node).model_dump(),
        history=[StageRunOut.model_validate(r) for r in runs],
    )
