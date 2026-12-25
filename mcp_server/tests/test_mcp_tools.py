from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest
from mcp.server.mcpserver.exceptions import ToolError


def call(env, tool: str, args: dict[str, Any] | None = None) -> dict[str, Any]:
    result = asyncio.run(env.mcp.call_tool(tool, args or {}))
    assert result.is_error is False
    return json.loads(result.content[0].text)


def _checkin_rack_with_bad_node(env) -> None:
    env.post(
        "/api/checkin", json={"level": "L11", "work_order_id": "L11-WO-0201", "serial_or_rack_id": "R03"}
    )
    env.sim.post("/sim/faults", json={"node_id": "R03-N07", "type": "bmc_no_ip"})
    env.sim.post("/sim/racks/R03/power-on")
    env.clock.advance(300)
    env.post("/api/detector/run")


def test_all_tools_are_read_only(env):
    tools = asyncio.run(env.mcp.list_tools())
    assert {t.name for t in tools} == {
        "list_work_orders",
        "get_rack_status",
        "get_node_status",
        "list_problems",
    }
    for t in tools:
        assert t.annotations.read_only_hint is True, t.name
        assert t.annotations.destructive_hint is False, t.name


def test_list_work_orders_filters_by_level(env):
    out = call(env, "list_work_orders", {"level": "L11"})
    assert [w["work_order_id"] for w in out["work_orders"]] == ["L11-WO-0201", "L11-WO-0202"]
    assert out["work_orders"][0]["units"] == 6


def test_get_rack_status_reports_problem_node(env):
    _checkin_rack_with_bad_node(env)
    out = call(env, "get_rack_status", {"rack_id": "R03"})
    assert (out["stage"], out["status"]) == ("bmc", "failed")
    assert out["nodes_by_stage"] == {"bmc:failed": 1, "firmware:pending": 17}
    assert [n["node_id"] for n in out["problem_nodes"]] == ["R03-N07"]


def test_get_node_status_by_id_and_serial(env):
    _checkin_rack_with_bad_node(env)
    by_id = call(env, "get_node_status", {"node": "R03-N07"})
    assert (by_id["stage"], by_id["status"]) == ("bmc", "failed")
    assert by_id["history"][-1]["detail"] == "BMC did not get an IP within 300s"

    by_serial = call(env, "get_node_status", {"node": by_id["serial"]})
    assert by_serial["node_id"] == "R03-N07"


def test_list_problems_groups_failures(env):
    assert call(env, "list_problems")["failed_count"] == 0
    _checkin_rack_with_bad_node(env)
    out = call(env, "list_problems")
    assert out["failed_count"] == 1
    assert out["by_stage"] == {"bmc": 1}
    assert out["affected_racks"] == ["R03"]
    assert call(env, "list_problems", {"level": "L10"})["failed_count"] == 0


def test_unknown_rack_becomes_tool_error(env):
    with pytest.raises(ToolError, match="rack R99 not found"):
        asyncio.run(env.mcp.call_tool("get_rack_status", {"rack_id": "R99"}))


def test_unknown_serial_becomes_tool_error(env):
    with pytest.raises(ToolError, match="no node with serial"):
        asyncio.run(env.mcp.call_tool("get_node_status", {"node": "SN-NOPE"}))
