"""Moving nodes and racks between stages, with a StageRun row for every attempt."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import Node, Rack, Stage, StageRun, StageStatus
from ..rules import next_stage, rack_rollup


async def open_run(session: AsyncSession, node: Node, stage: Stage) -> StageRun:
    """Latest run of `stage` for `node`, if it is still open (no end time)."""
    run = await session.scalar(
        select(StageRun)
        .where(StageRun.node_id == node.id, StageRun.stage == stage)
        .order_by(StageRun.id.desc())
        .limit(1)
    )
    return run


def start(session: AsyncSession, node: Node, stage: Stage, now: datetime) -> None:
    node.current_stage = stage
    node.stage_status = StageStatus.RUNNING
    session.add(
        StageRun(
            level=node.level,
            node_id=node.id,
            rack_id=node.rack_id,
            stage=stage,
            status=StageStatus.RUNNING,
            started_at=now,
        )
    )


def record_instant(session: AsyncSession, node: Node, stage: Stage, now: datetime, detail: str = "") -> None:
    session.add(
        StageRun(
            level=node.level,
            node_id=node.id,
            rack_id=node.rack_id,
            stage=stage,
            status=StageStatus.PASSED,
            started_at=now,
            ended_at=now,
            detail=detail,
        )
    )


async def finish(
    session: AsyncSession, node: Node, status: StageStatus, now: datetime, detail: str = ""
) -> None:
    """Close the node's current stage as passed or failed.

    Passed moves the node to the next stage (pending). A failed run stays the
    node's current stage; if it later passes, a new run records the recovery.
    """
    stage = node.current_stage
    run = await open_run(session, node, stage)
    if run is None or run.ended_at is not None:
        run = StageRun(
            level=node.level,
            node_id=node.id,
            rack_id=node.rack_id,
            stage=stage,
            status=status,
            started_at=now,
        )
        session.add(run)
    run.status = status
    run.ended_at = now
    run.detail = detail
    if status is StageStatus.PASSED:
        node.current_stage = next_stage(stage)
        node.stage_status = StageStatus.PENDING
    else:
        node.stage_status = StageStatus.FAILED


def rollup_rack(rack: Rack) -> None:
    rack.current_stage, rack.stage_status = rack_rollup((n.current_stage, n.stage_status) for n in rack.nodes)
