from __future__ import annotations


def _checkin(api, level: str, wo: str, target: str):
    return api.post("/api/checkin", json={"level": level, "work_order_id": wo, "serial_or_rack_id": target})


def test_l10_checkin_moves_node_to_bmc(api):
    r = _checkin(api, "L10", "L10-WO-0101", "SN-DEMO-0001")
    assert r.status_code == 201
    assert r.json() == {
        "level": "L10",
        "work_order_id": "L10-WO-0101",
        "node_ids": ["L10-0001"],
        "remaining": 19,
    }

    node = api.get("/api/nodes/L10-0001").json()
    assert (node["current_stage"], node["stage_status"]) == ("bmc", "running")
    assert [(h["stage"], h["status"]) for h in node["history"]] == [("checkin", "passed"), ("bmc", "running")]

    wo = next(w for w in api.get("/api/work-orders").json() if w["id"] == "L10-WO-0101")
    assert wo["checked_in"] == 1


def test_l10_checkin_twice_is_conflict(api):
    _checkin(api, "L10", "L10-WO-0101", "SN-DEMO-0001")
    r = _checkin(api, "L10", "L10-WO-0101", "SN-DEMO-0001")
    assert r.status_code == 409


def test_l10_serial_from_other_work_order_is_rejected(api):
    r = _checkin(api, "L10", "L10-WO-0101", "SN-DEMO-0021")
    assert r.status_code == 400
    assert "not part of L10-WO-0101" in r.json()["error"]["message"]


def test_level_must_match_work_order(api):
    assert _checkin(api, "L11", "L10-WO-0101", "R01").status_code == 400
    assert _checkin(api, "L10", "NOPE", "SN-DEMO-0001").status_code == 404


def test_l11_checkin_brings_18_nodes(api):
    r = _checkin(api, "L11", "L11-WO-0201", "R03")
    assert r.status_code == 201
    body = r.json()
    assert len(body["node_ids"]) == 18
    assert body["remaining"] == 5

    rack = api.get("/api/l11/racks/R03").json()
    assert (rack["current_stage"], rack["stage_status"]) == ("bmc", "running")
    assert rack["nodes_at_stage"]["running"] == 18


def test_rack_from_other_work_order_is_rejected(api):
    assert _checkin(api, "L11", "L11-WO-0201", "R08").status_code == 400
