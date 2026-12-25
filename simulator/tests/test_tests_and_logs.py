from __future__ import annotations

from sim_timing import L10_T, L11_T


def _run(client, clock, node_id: str, level: str, seconds: float) -> dict:
    r = client.post(f"/sim/nodes/{node_id}/tests", json={"level": level})
    assert r.status_code == 202
    clock.advance(seconds)
    return client.get(f"/sim/nodes/{node_id}/tests/{level}").json()


def test_l10_passes_on_healthy_node(client, clock, ready):
    ready("L10-0001")
    run = _run(client, clock, "L10-0001", "L10", L10_T)
    assert run["status"] == "passed"
    assert run["percent"] == 100
    assert all(i["result"] == "pass" for i in run["items"])


def test_test_reports_progress_while_running(client, clock, ready):
    ready("L10-0001")
    run = _run(client, clock, "L10-0001", "L10", L10_T / 2)
    assert run["status"] == "running"
    assert 40 <= run["percent"] <= 60


def test_l10_fails_when_gpu_missing(client, clock, ready):
    ready("L10-0003")
    client.post("/sim/faults", json={"node_id": "L10-0003", "type": "gpu_missing"})
    run = _run(client, clock, "L10-0003", "L10", L10_T)
    assert run["status"] == "failed"
    failed = [i for i in run["items"] if i["result"] == "fail"]
    assert [i["name"] for i in failed] == ["gpu_inventory"]
    assert "found 3" in failed[0]["detail"]


def test_l11_fails_when_nvlink_down(client, clock, ready):
    ready("R05-N02")
    client.post("/sim/faults", json={"node_id": "R05-N02", "type": "nvlink_down"})
    run = _run(client, clock, "R05-N02", "L11", L11_T)
    assert run["status"] == "failed"
    assert run["failures"] == ["nvlink_topology: port GPU1_Link5 is LinkDown"]


def test_nvlink_fault_does_not_fail_l10(client, clock, ready):
    ready("R05-N02")
    client.post("/sim/faults", json={"node_id": "R05-N02", "type": "nvlink_down"})
    assert _run(client, clock, "R05-N02", "L10", L10_T)["status"] == "passed"


def test_l11_needs_rack_node(client, ready):
    ready("L10-0001")
    r = client.post("/sim/nodes/L10-0001/tests", json={"level": "L11"})
    assert r.status_code == 400


def test_stop_marks_run_failed(client, clock, ready):
    ready("L10-0001")
    client.post("/sim/nodes/L10-0001/tests", json={"level": "L10"})
    run = client.post("/sim/nodes/L10-0001/tests/L10/stop").json()
    assert run["status"] == "failed"
    assert run["failures"] == ["stopped by operator"]


def test_logs_unavailable_while_running(client, ready):
    ready("L10-0001")
    client.post("/sim/nodes/L10-0001/tests", json={"level": "L10"})
    assert client.get("/sim/nodes/L10-0001/logs/L10").status_code == 400


def test_log_bundle_is_complete_and_mentions_xid(client, clock, ready):
    ready("L10-0003")
    client.post("/sim/faults", json={"node_id": "L10-0003", "type": "gpu_missing"})
    _run(client, clock, "L10-0003", "L10", L10_T)

    bundle = client.get("/sim/nodes/L10-0003/logs/L10").json()
    names = [f["name"] for f in bundle["files"]]
    assert names == bundle["manifest"]
    diag = next(f for f in bundle["files"] if f["name"] == "gpu_diag.log")
    assert "Xid 79" in diag["content"]
    assert "GPU_2: NOT FOUND" in diag["content"]


def test_log_incomplete_fault_drops_files(client, clock, ready):
    ready("R01-N01")
    client.post("/sim/faults", json={"node_id": "R01-N01", "type": "log_incomplete"})
    _run(client, clock, "R01-N01", "L11", L11_T)

    bundle = client.get("/sim/nodes/R01-N01/logs/L11").json()
    names = {f["name"] for f in bundle["files"]}
    missing = set(bundle["manifest"]) - names
    assert missing == {"gpu_diag.log", "nvlink_status.log"}


def test_config_can_shorten_timings_for_demo(client, clock):
    cfg = client.put("/sim/config", json={"bmc_boot_seconds": 2}).json()
    assert cfg["bmc_boot_seconds"] == 2
    client.post("/sim/nodes/L10-0009/power-on")
    clock.advance(2)
    assert client.get("/sim/nodes/L10-0009").json()["bmc_state"] == "ready"


def test_reset_restores_fleet(client, clock, ready):
    ready("L10-0001")
    client.post("/sim/faults", json={"node_id": "L10-0001", "type": "gpu_missing"})
    client.post("/sim/reset")
    assert client.get("/sim/nodes/L10-0001").json()["bmc_state"] == "off"
    assert client.get("/sim/faults").json() == []
