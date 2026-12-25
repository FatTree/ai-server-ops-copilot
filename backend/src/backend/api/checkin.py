from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from ..deps import clock, db_session
from ..schemas import CheckInIn, CheckInOut
from ..services.checkin import check_in

router = APIRouter(prefix="/api", tags=["check-in"])


@router.post("/checkin", status_code=status.HTTP_201_CREATED)
async def post_checkin(
    body: CheckInIn,
    session: AsyncSession = Depends(db_session),
    now: Callable[[], datetime] = Depends(clock),
) -> CheckInOut:
    node_ids, remaining = await check_in(
        session,
        level=body.level,
        work_order_id=body.work_order_id,
        target=body.serial_or_rack_id.strip(),
        now=now(),
    )
    return CheckInOut(
        level=body.level, work_order_id=body.work_order_id, node_ids=node_ids, remaining=remaining
    )
