from __future__ import annotations

ROOT = "/bmc/R03-N04/redfish/v1"


def test_service_root_links(client, ready):
    ready("R03-N04")
    body = client.get(ROOT).json()
    assert body["Systems"]["@odata.id"] == f"{ROOT}/Systems"
    assert body["UpdateService"]["@odata.id"] == f"{ROOT}/UpdateService"


def test_system_reports_serial_model_and_rack(client, ready):
    ready("R03-N04")
    s = client.get(f"{ROOT}/Systems/1").json()
    assert s["SerialNumber"].startswith("SN-DEMO-")
    assert s["Model"] == "GB200"
    assert s["Status"]["Health"] == "OK"
    assert s["ProcessorSummary"]["Count"] == 4
    assert s["Oem"]["Sim"] == {"RackId": "R03", "Slot": 4, "Level": "L11"}


def test_gpu_missing_fault_drops_one_processor(client, ready):
    ready("R03-N04")
    client.post("/sim/faults", json={"node_id": "R03-N04", "type": "gpu_missing"})

    procs = client.get(f"{ROOT}/Systems/1/Processors").json()
    ids = [m["@odata.id"].rsplit("/", 1)[1] for m in procs["Members"]]
    assert ids == ["GPU_0", "GPU_1", "GPU_3"]
    assert client.get(f"{ROOT}/Systems/1/Processors/GPU_2").status_code == 404
    assert client.get(f"{ROOT}/Systems/1").json()["Status"]["Health"] == "Critical"

    entries = client.get(f"{ROOT}/Systems/1/LogServices/EventLog/Entries").json()["Members"]
    assert any(e["MessageId"] == "Sim.GpuMissing" for e in entries)


def test_nvlink_down_fault_marks_one_port(client, ready):
    ready("R03-N04")
    ports = client.get(f"{ROOT}/Fabrics/NVLink/Ports").json()
    assert ports["Members@odata.count"] == 4 * 18
    assert all(p["LinkStatus"] == "LinkUp" for p in ports["Members"])

    client.post("/sim/faults", json={"node_id": "R03-N04", "type": "nvlink_down"})
    down = [
        p["Id"]
        for p in client.get(f"{ROOT}/Fabrics/NVLink/Ports").json()["Members"]
        if p["LinkStatus"] == "LinkDown"
    ]
    assert down == ["GPU1_Link5"]


def test_firmware_inventory_shows_seeded_old_version(client, ready):
    ready("R03-N04")
    inv = client.get(f"{ROOT}/UpdateService/FirmwareInventory").json()
    versions = {m["Id"]: m["Version"] for m in inv["Members"]}
    assert versions == {"BMC": "1.6.0", "BIOS": "2.3.1", "GPU": "95.02.B3"}
