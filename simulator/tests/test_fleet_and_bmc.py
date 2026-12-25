from __future__ import annotations

from sim_timing import BOOT


def test_fleet_has_l10_nodes_and_l11_racks(client):
    l10 = client.get("/sim/nodes", params={"level": "L10"}).json()
    l11 = client.get("/sim/nodes", params={"level": "L11"}).json()
    assert len(l10) == 60
    assert len(l11) == 180
    assert len(client.get("/sim/nodes", params={"rack_id": "R03"}).json()) == 18


def test_fleet_data_is_fake(client):
    node = client.get("/sim/nodes/L10-0001").json()
    assert node["serial"].startswith("SN-DEMO-")
    assert node["mac"].startswith("02:00:00:")


def test_bmc_is_off_until_power_on(client):
    assert client.get("/sim/nodes/L10-0001").json()["bmc_state"] == "off"
    r = client.get("/bmc/L10-0001/redfish/v1/Systems/1")
    assert r.status_code == 503
    assert r.json()["error"]["code"] == "bmc_unavailable"


def test_bmc_boots_then_gets_ip(client, clock):
    client.post("/sim/nodes/L10-0001/power-on")
    assert client.get("/sim/nodes/L10-0001").json()["bmc_state"] == "booting"
    assert client.get("/sim/dhcp/leases").json() == []

    clock.advance(BOOT)
    node = client.get("/sim/nodes/L10-0001").json()
    assert node["bmc_state"] == "ready"
    assert node["ip"].startswith("10.20.")
    leases = client.get("/sim/dhcp/leases").json()
    assert [lease["node_id"] for lease in leases] == ["L10-0001"]


def test_power_on_rack_powers_18_nodes(client, clock):
    nodes = client.post("/sim/racks/R01/power-on").json()
    assert len(nodes) == 18
    clock.advance(BOOT)
    assert len(client.get("/sim/dhcp/leases").json()) == 18


def test_unknown_node_and_rack_return_404(client):
    assert client.get("/sim/nodes/NOPE").status_code == 404
    assert client.post("/sim/racks/R99/power-on").status_code == 404


def test_fault_bmc_no_ip_keeps_node_off_dhcp(client, clock):
    client.post("/sim/faults", json={"node_id": "R03-N07", "type": "bmc_no_ip"})
    client.post("/sim/racks/R03/power-on")
    clock.advance(BOOT)

    leased = {lease["node_id"] for lease in client.get("/sim/dhcp/leases").json()}
    assert "R03-N07" not in leased
    assert len(leased) == 17
    assert client.get("/sim/nodes/R03-N07").json()["bmc_state"] == "no_ip"
    assert client.get("/bmc/R03-N07/redfish/v1").status_code == 503


def test_clearing_fault_recovers_bmc(client, clock, ready):
    client.post("/sim/faults", json={"node_id": "L10-0002", "type": "bmc_no_ip"})
    ready("L10-0002")
    assert client.get("/sim/nodes/L10-0002").json()["bmc_state"] == "no_ip"

    client.delete("/sim/faults/L10-0002")  # operator re-seats the RJ45
    assert client.get("/sim/nodes/L10-0002").json()["bmc_state"] == "ready"
    assert client.get("/sim/faults").json() == []
