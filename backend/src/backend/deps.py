from __future__ import annotations

from collections.abc import AsyncIterator, Callable
from datetime import datetime

import httpx
from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncSession


async def db_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with request.app.state.sessionmaker() as session:
        yield session


def sim_client(request: Request) -> httpx.AsyncClient:
    return request.app.state.sim


def clock(request: Request) -> Callable[[], datetime]:
    return request.app.state.clock
