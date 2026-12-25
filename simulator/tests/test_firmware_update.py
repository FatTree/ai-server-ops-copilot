from __future__ import annotations

from sim_timing import FW

ROOT = "/bmc/R03-N04/redfish/v1"
ACTION = f"{ROOT}/UpdateService/Actions/UpdateService.SimpleUpdate"


def _gpu_version(client) -> str:
    inv = client.get(f"{ROOT}/UpdateService/FirmwareInventory").json()
    return {m["Id"]: m["Version"] for m in inv["Members"]}["GPU"]


def test_simple_update_runs_as_task_and_applies_version(client, clock, ready):
    ready("R03-N04")
    r = client.post(ACTION, json={"ImageURI": "fw://GPU/96.00.A1"})
    assert r.status_code == 202
    task_url = r.headers["Location"]
    assert r.json()["TaskState"] == "Running"

    clock.advance(FW / 2)
    mid = client.get(task_url).json()
    assert mid["TaskState"] == "Running"
    assert 40 <= mid["PercentComplete"] <= 60
    assert _gpu_version(client) == "95.02.B3"

    clock.advance(FW / 2)
    done = client.get(task_url).json()
    assert done["TaskState"] == "Completed"
    assert done["PercentComplete"] == 100
    assert done["Oem"]["Sim"]["FromVersion"] == "95.02.B3"
    assert _gpu_version(client) == "96.00.A1"


def test_update_fault_leaves_old_version(client, clock, ready):
    ready("R03-N04")
    client.post("/sim/faults", json={"node_id": "R03-N04", "type": "firmware_update_fail"})
    task_url = client.post(ACTION, json={"ImageURI": "fw://GPU/96.00.A1"}).headers["Location"]
    clock.advance(FW)

    assert client.get(task_url).json()["TaskState"] == "Exception"
    assert _gpu_version(client) == "95.02.B3"


def test_second_update_while_running_is_rejected(client, ready):
    ready("R03-N04")
    client.post(ACTION, json={"ImageURI": "fw://GPU/96.00.A1"})
    r = client.post(ACTION, json={"ImageURI": "fw://BMC/1.6.0"})
    assert r.status_code == 409


def test_bad_image_uri_is_rejected(client, ready):
    ready("R03-N04")
    assert client.post(ACTION, json={"ImageURI": "http://evil/x.bin"}).status_code == 400
    assert client.post(ACTION, json={"ImageURI": "fw://GPU/0.0.0"}).status_code == 400


def test_update_needs_bmc_up(client):
    r = client.post(ACTION, json={"ImageURI": "fw://GPU/96.00.A1"})
    assert r.status_code == 503
