from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sim_timing import BOOT, FW, L10_T, L11_T

from simulator.app import create_app
from simulator.clock import FakeClock
from simulator.state import SimConfig


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def client(clock: FakeClock) -> TestClient:
    config = SimConfig(
        bmc_boot_seconds=BOOT,
        firmware_update_seconds=FW,
        l10_test_seconds=L10_T,
        l11_test_seconds=L11_T,
    )
    return TestClient(create_app(clock=clock, config=config))


@pytest.fixture
def ready(client: TestClient, clock: FakeClock):
    """Power on a node and wait until its BMC is up."""

    def _ready(node_id: str) -> None:
        assert client.post(f"/sim/nodes/{node_id}/power-on").status_code == 200
        clock.advance(BOOT)

    return _ready
