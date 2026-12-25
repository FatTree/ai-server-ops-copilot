"""Backend API.

Run:  uvicorn backend.app:app --app-dir backend/src --host 127.0.0.1 --port 8000
Needs the simulator on SIMULATOR_URL (default http://127.0.0.1:8001).
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator, Callable
from datetime import datetime

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import checkin, l10, l11, system, work_orders
from .config import Settings
from .db import create_tables, make_engine, make_sessionmaker
from .errors import AppError
from .models import utcnow
from .seed import seed
from .services.detector import detector_loop

log = logging.getLogger(__name__)


async def _seed_with_retry(sessionmaker, sim: httpx.AsyncClient, attempts: int = 30) -> None:
    for i in range(attempts):
        try:
            async with sessionmaker() as session:
                await seed(session, sim)
            return
        except httpx.HTTPError as exc:
            log.warning("waiting for simulator (%s/%s): %s", i + 1, attempts, exc)
            await asyncio.sleep(1)
    raise RuntimeError("simulator not reachable; cannot seed demo data")


def create_app(
    settings: Settings | None = None,
    sim: httpx.AsyncClient | None = None,
    clock: Callable[[], datetime] = utcnow,
) -> FastAPI:
    settings = settings or Settings.from_env()

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await create_tables(app.state.engine)
        await _seed_with_retry(app.state.sessionmaker, app.state.sim)
        task = None
        if settings.detector_enabled:
            task = asyncio.create_task(
                detector_loop(
                    app.state.sessionmaker,
                    app.state.sim,
                    settings.detector_interval_seconds,
                    settings.probe_concurrency,
                    clock,
                )
            )
        yield
        if task:
            task.cancel()
        await app.state.sim.aclose()
        await app.state.engine.dispose()

    app = FastAPI(title="AI Server Test Monitor API", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = make_engine(settings.database_url)
    app.state.sessionmaker = make_sessionmaker(app.state.engine)
    app.state.sim = sim or httpx.AsyncClient(base_url=settings.simulator_url)
    app.state.clock = clock

    for router in (system.router, work_orders.router, checkin.router, l10.router, l11.router):
        app.include_router(router)

    @app.exception_handler(AppError)
    async def _app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status, content={"error": {"code": exc.code, "message": str(exc)}}
        )

    return app


def __getattr__(name: str) -> FastAPI:
    # `uvicorn backend.app:app` builds the app on first access, not at import time.
    if name == "app":
        globals()["app"] = create_app()
        return globals()["app"]
    raise AttributeError(name)
