from __future__ import annotations

from backend_consts import SIM_BOOT_SECONDS


def _checkin(api, level: str, wo: str, target: str) -> None:
    r = api.post("/api/checkin", json={"level": level, "work_order_id": wo, "serial_or_rack_id": target})
    assert r.status_code == 201, r.text


def _detect(api) -> dict:
    r = api.post("/api/detector/run")
    assert r.status_code == 200, r.text
    return r.json()


def test_node_waits_while_bmc_boots_then_passes(api):
    _checkin(api, "L10", "L10-WO-0101", "SN-DEMO-0001")
    api.sim.post("/sim/nodes/L10-0001/power-on")  # operator plugged it in

    assert _detect(api)["waiting"] == ["L10-0001"]

    api.clock.advance(SIM_BOOT_SECONDS)
    assert _detect(api)["passed"] == ["L10-0001"]

    node = api.get("/api/nodes/L10-0001").json()
    assert (node["current_stage"], node["stage_status"]) == ("firmware", "pending")
    assert node["bmc_ip"].startswith("10.20.")


def test_bmc_without_ip_fails_after_timeout(api):
    _checkin(api, "L10", "L10-WO-0101", "SN-DEMO-0002")
    api.sim.post("/sim/faults", json={"node_id": "L10-0002", "type": "bmc_no_ip"})
    api.sim.post("/sim/nodes/L10-0002/power-on")

    api.clock.advance(299)
    assert _detect(api)["waiting"] == ["L10-0002"]

    api.clock.advance(1)
    assert _detect(api)["failed"] == ["L10-0002"]
    node = api.get("/api/nodes/L10-0002").json()
    assert (node["current_stage"], node["stage_status"]) == ("bmc", "failed")
    assert "within 300s" in node["history"][-1]["detail"]


def test_failed_node_recovers_after_fix(api):
    _checkin(api, "L10", "L10-WO-0101", "SN-DEMO-0002")
    api.sim.post("/sim/faults", json={"node_id": "L10-0002", "type": "bmc_no_ip"})
    api.sim.post("/sim/nodes/L10-0002/power-on")
    api.clock.advance(300)
    _detect(api)

    api.sim.delete("/sim/faults/L10-0002")  # re-seated RJ45
    assert _detect(api)["passed"] == ["L10-0002"]
    node = api.get("/api/nodes/L10-0002").json()
    assert node["current_stage"] == "firmware"
    bmc_runs = [h for h in node["history"] if h["stage"] == "bmc"]
    assert [r["status"] for r in bmc_runs] == ["failed", "passed"]
    assert bmc_runs[-1]["detail"] == "recovered"


def test_timeout_setting_is_used(api):
    api.put("/api/settings/bmc_detect_timeout_sec", json={"value": 30})
    _checkin(api, "L10", "L10-WO-0101", "SN-DEMO-0003")  # never powered on
    api.clock.advance(30)
    assert _detect(api)["failed"] == ["L10-0003"]


def test_rack_with_one_bad_node_shows_failed(api):
    _checkin(api, "L11", "L11-WO-0201", "R03")
    api.sim.post("/sim/faults", json={"node_id": "R03-N07", "type": "bmc_no_ip"})
    api.sim.post("/sim/racks/R03/power-on")

    api.clock.advance(SIM_BOOT_SECONDS)
    report = _detect(api)
    assert len(report["passed"]) == 17
    rack = api.get("/api/l11/racks/R03").json()
    assert (rack["current_stage"], rack["stage_status"]) == ("bmc", "running")
    assert rack["nodes_at_stage"] == {"pending": 0, "running": 1, "passed": 0, "failed": 0}

    api.clock.advance(300)
    assert _detect(api)["failed"] == ["R03-N07"]
    rack = api.get("/api/l11/racks/R03").json()
    assert (rack["current_stage"], rack["stage_status"]) == ("bmc", "failed")

    api.sim.delete("/sim/faults/R03-N07")
    _detect(api)
    rack = api.get("/api/l11/racks/R03").json()
    assert (rack["current_stage"], rack["stage_status"]) == ("firmware", "pending")


def test_simulator_down_skips_cycle_without_failing_nodes(api, monkeypatch):
    _checkin(api, "L10", "L10-WO-0101", "SN-DEMO-0004")
    api.clock.advance(600)

    import httpx

    sim_client = api.app.state.sim

    async def boom(*args, **kwargs):
        raise httpx.ConnectError("simulator down")

    monkeypatch.setattr(sim_client, "get", boom)
    assert _detect(api)["skipped"] is True
    node = api.get("/api/nodes/L10-0004").json()
    assert node["stage_status"] == "running"
