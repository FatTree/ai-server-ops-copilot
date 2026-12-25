from __future__ import annotations


def test_seed_creates_projects_and_work_orders(api):
    assert [p["id"] for p in api.get("/api/projects").json()] == ["PRJ-GB200", "PRJ-GB300"]
    wos = api.get("/api/work-orders").json()
    assert {w["id"]: (w["level"], w["quantity"]) for w in wos} == {
        "L10-WO-0101": ("L10", 20),
        "L10-WO-0102": ("L10", 20),
        "L10-WO-0103": ("L10", 20),
        "L11-WO-0201": ("L11", 6),
        "L11-WO-0202": ("L11", 4),
    }


def test_work_orders_filter_by_level_and_project(api):
    l11 = api.get("/api/work-orders", params={"level": "L11"}).json()
    assert [w["id"] for w in l11] == ["L11-WO-0201", "L11-WO-0202"]
    gb300 = api.get("/api/work-orders", params={"project_id": "PRJ-GB300"}).json()
    assert [w["id"] for w in gb300] == ["L10-WO-0103", "L11-WO-0202"]


def test_l10_list_filters_by_work_order(api):
    nodes = api.get("/api/l10/nodes", params={"work_order_id": "L10-WO-0103"}).json()
    assert len(nodes) == 20
    assert {n["model"] for n in nodes} == {"GB300"}
    assert all(n["current_stage"] == "checkin" and n["stage_status"] == "pending" for n in nodes)


def test_l11_rack_has_18_nodes(api):
    racks = api.get("/api/l11/racks", params={"work_order_id": "L11-WO-0201"}).json()
    assert [r["id"] for r in racks] == ["R01", "R02", "R03", "R04", "R05", "R06"]
    assert all(r["node_count"] == 18 for r in racks)

    rack = api.get("/api/l11/racks/R03").json()
    assert [n["slot"] for n in rack["nodes"]] == list(range(1, 19))


def test_search_nodes_by_serial_and_rack(api):
    by_serial = api.get("/api/nodes", params={"serial": "SN-DEMO-0001"}).json()
    assert [n["id"] for n in by_serial] == ["L10-0001"]
    in_rack = api.get("/api/nodes", params={"rack_id": "R02"}).json()
    assert len(in_rack) == 18
    assert api.get("/api/nodes", params={"status": "failed"}).json() == []


def test_unknown_ids_return_404_with_error_shape(api):
    r = api.get("/api/l11/racks/R99")
    assert r.status_code == 404
    assert r.json() == {"error": {"code": "not_found", "message": "rack R99 not found"}}
    assert api.get("/api/nodes/NOPE").status_code == 404


def test_settings_default_and_update(api):
    assert api.get("/api/settings").json() == [{"key": "bmc_detect_timeout_sec", "value": "300"}]
    assert api.put("/api/settings/bmc_detect_timeout_sec", json={"value": 30}).json()["value"] == "30"
    assert api.put("/api/settings/bmc_detect_timeout_sec", json={"value": 1}).status_code == 400
    assert api.put("/api/settings/nope", json={"value": 30}).status_code == 404
