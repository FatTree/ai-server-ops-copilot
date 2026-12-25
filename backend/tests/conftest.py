"""Backend tests run against the real simulator app, in-process, on a shared FakeClock.

DB: in-memory SQLite by default. Set TEST_DATABASE_URL to run on PostgreSQL (CI does).
"""

from __future__ import annotations

import os
from datetime import UTC, datetime

import httpx
import pytest
from backend_consts import SIM_BOOT_SECONDS
from fastapi.testclient import TestClient

from backend.app import create_app
from backend.config import Settings
from backend.db import drop_tables
from simulator.app import create_app as create_sim_app
from simulator.clock import FakeClock
from simulator.state import SimConfig


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def sim_app(fake_clock: FakeClock):
    return create_sim_app(clock=fake_clock, config=SimConfig(bmc_boot_seconds=SIM_BOOT_SECONDS))


@pytest.fixture
def api(sim_app, fake_clock: FakeClock):
    """Backend TestClient; also exposes `.sim` (a client for the simulator) and `.clock`."""
    sim_http = httpx.AsyncClient(transport=httpx.ASGITransport(app=sim_app), base_url="http://sim")
    settings = Settings(
        database_url=os.getenv("TEST_DATABASE_URL", "sqlite+aiosqlite://"),
        detector_enabled=False,
    )
    app = create_app(
        settings=settings,
        sim=sim_http,
        clock=lambda: datetime.fromtimestamp(fake_clock.now(), UTC).replace(tzinfo=None),
    )
    with TestClient(app) as client, TestClient(sim_app) as sim:
        client.sim = sim
        client.clock = fake_clock
        yield client
        client.portal.call(drop_tables, app.state.engine)
