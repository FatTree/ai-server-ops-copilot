from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

import httpx
from fastapi import APIRouter, Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..deps import clock, db_session, sim_client
from ..models import Setting
from ..schemas import DetectionOut, SettingIn, SettingOut
from ..services import detector
from ..services.settings import set_value

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/settings")
async def list_settings(session: AsyncSession = Depends(db_session)) -> list[SettingOut]:
    return [
        SettingOut.model_validate(s) for s in await session.scalars(select(Setting).order_by(Setting.key))
    ]


@router.put("/settings/{key}")
async def put_setting(key: str, body: SettingIn, session: AsyncSession = Depends(db_session)) -> SettingOut:
    return SettingOut.model_validate(await set_value(session, key, body.value))


@router.post("/detector/run")
async def run_detector(
    request: Request,
    session: AsyncSession = Depends(db_session),
    sim: httpx.AsyncClient = Depends(sim_client),
    now: Callable[[], datetime] = Depends(clock),
) -> DetectionOut:
    """Run one BMC detection cycle now (the background loop also runs every 10 s)."""
    report = await detector.run_cycle(session, sim, now(), request.app.state.settings.probe_concurrency)
    return DetectionOut(**vars(report))
