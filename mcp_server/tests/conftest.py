"""MCP tool tests run against the real backend + simulator, in-process."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.app import create_app as create_backend_app
from backend.config import Settings
from backend.db import drop_tables
from ops_mcp.backend_api import BackendError
from ops_mcp.server import build_server
from simulator.app import create_app as create_sim_app
from simulator.clock import FakeClock
from simulator.state import SimConfig


class TestClientBackend:
    """BackendAPI adapter over FastAPI's TestClient (same error handling as HttpBackend)."""

    __test__ = False

    def __init__(self, client: TestClient) -> None:
        self.client = client

    async def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        clean = {k: v for k, v in (params or {}).items() if v is not None}
        r = self.client.get(path, params=clean)
        if r.status_code >= 400:
            raise BackendError(r.status_code, r.json()["error"]["message"])
        return r.json()


@pytest.fixture
def env():
    clock = FakeClock()
    sim_app = create_sim_app(clock=clock, config=SimConfig(bmc_boot_seconds=20))
    sim_http = httpx.AsyncClient(transport=httpx.ASGITransport(app=sim_app), base_url="http://sim")
    app = create_backend_app(
        settings=Settings(
            database_url=os.getenv("TEST_DATABASE_URL", "sqlite+aiosqlite://"), detector_enabled=False
        ),
        sim=sim_http,
        clock=lambda: datetime.fromtimestamp(clock.now(), UTC).replace(tzinfo=None),
    )
    with TestClient(app) as api, TestClient(sim_app) as sim:
        api.sim = sim
        api.clock = clock
        api.mcp = build_server(TestClientBackend(api))
        yield api
        api.portal.call(drop_tables, app.state.engine)
