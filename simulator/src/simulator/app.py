"""Redfish BMC simulator.

Run:  uvicorn simulator.app:app --host 127.0.0.1 --port 8001
Docs: http://127.0.0.1:8001/docs
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from . import control, redfish
from .clock import Clock, SystemClock
from .state import BadRequest, BmcUnavailable, Conflict, NotFound, SimConfig, SimState

ERRORS: dict[type[Exception], tuple[int, str]] = {
    NotFound: (404, "not_found"),
    BmcUnavailable: (503, "bmc_unavailable"),
    Conflict: (409, "conflict"),
    BadRequest: (400, "bad_request"),
}


def create_app(clock: Clock | None = None, config: SimConfig | None = None) -> FastAPI:
    app = FastAPI(
        title="AI Server Redfish Simulator",
        version="0.1.0",
        description="Fake BMCs for L10 / L11 demo fleets. All data is invented.",
    )
    app.state.sim = SimState(clock or SystemClock(), config)
    app.include_router(redfish.router)
    app.include_router(control.router)

    for exc_type, (code, name) in ERRORS.items():

        async def handler(_: Request, exc: Exception, code: int = code, name: str = name) -> JSONResponse:
            return JSONResponse(status_code=code, content={"error": {"code": name, "message": str(exc)}})

        app.add_exception_handler(exc_type, handler)

    return app


app = create_app()
