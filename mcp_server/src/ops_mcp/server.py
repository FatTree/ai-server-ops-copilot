"""MCP tools (AGENTS.md §5.2): every tool here is read-only.

The same tools will back the in-app agent (W5+) and any MCP client such as
Claude Desktop or Cursor. Answers are compact on purpose: they go into an LLM's
context, so they carry ids, stages, statuses and counts, not raw API dumps.
"""

from __future__ import annotations

from collections import Counter
from typing import Any, Literal

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from .backend_api import BackendAPI, BackendError

READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True)

INSTRUCTIONS = """\
Tools for an AI server production line that runs L10 (single node) and L11 (rack of
18 compute nodes) tests. Stages in order: checkin, bmc, firmware, test, logs, done.
Each node/rack has a stage_status: pending, running, passed, failed.
All tools are read-only. Quote node, rack and work-order ids exactly as returned.
"""

Level = Literal["L10", "L11"]


def _node_brief(n: dict[str, Any]) -> dict[str, Any]:
    return {
        "node_id": n["id"],
        "serial": n["serial"],
        "level": n["level"],
        "rack_id": n["rack_id"],
        "slot": n["slot"],
        "work_order_id": n["work_order_id"],
        "stage": n["current_stage"],
        "status": n["stage_status"],
        "bmc_ip": n["bmc_ip"],
    }


async def _call(api: BackendAPI, path: str, params: dict[str, Any] | None = None) -> Any:
    try:
        return await api.get(path, params)
    except BackendError as exc:
        raise ToolError(str(exc)) from exc


def build_server(api: BackendAPI) -> MCPServer:
    mcp = MCPServer("ai-server-test-monitor", instructions=INSTRUCTIONS, version="0.1.0")

    @mcp.tool(annotations=READ_ONLY)
    async def list_work_orders(level: Level | None = None, project_id: str | None = None) -> dict[str, Any]:
        """List work orders with how many units are checked in.

        L10 work orders hold single nodes; L11 work orders hold racks.
        """
        wos = await _call(api, "/api/work-orders", {"level": level, "project_id": project_id})
        return {
            "work_orders": [
                {
                    "work_order_id": w["id"],
                    "project_id": w["project_id"],
                    "level": w["level"],
                    "units": w["quantity"],
                    "checked_in": w["checked_in"],
                    "due_date": w["due_date"],
                }
                for w in wos
            ]
        }

    @mcp.tool(annotations=READ_ONLY)
    async def get_rack_status(rack_id: str) -> dict[str, Any]:
        """Status of one L11 rack and its 18 compute nodes.

        The rack sits at its slowest node's stage. `problem_nodes` lists nodes that failed.
        """
        rack = await _call(api, f"/api/l11/racks/{rack_id}")
        nodes = [_node_brief(n) for n in rack["nodes"]]
        by_stage = Counter(f"{n['stage']}:{n['status']}" for n in nodes)
        return {
            "rack_id": rack["id"],
            "work_order_id": rack["work_order_id"],
            "checked_in_at": rack["checked_in_at"],
            "stage": rack["current_stage"],
            "status": rack["stage_status"],
            "node_count": rack["node_count"],
            "nodes_by_stage": dict(sorted(by_stage.items())),
            "problem_nodes": [n for n in nodes if n["status"] == "failed"],
        }

    @mcp.tool(annotations=READ_ONLY)
    async def get_node_status(node: str) -> dict[str, Any]:
        """Status and stage history of one compute node.

        `node` is a node id (e.g. L10-0001, R03-N07) or a serial (e.g. SN-DEMO-0001).
        """
        node_id = node
        if node.upper().startswith("SN-"):
            found = await _call(api, "/api/nodes", {"serial": node})
            if not found:
                raise ToolError(f"no node with serial {node}")
            node_id = found[0]["id"]
        detail = await _call(api, f"/api/nodes/{node_id}")
        return {
            **_node_brief(detail),
            "checked_in_at": detail["checked_in_at"],
            "history": [
                {
                    "stage": h["stage"],
                    "status": h["status"],
                    "started_at": h["started_at"],
                    "ended_at": h["ended_at"],
                    "detail": h["detail"],
                }
                for h in detail["history"]
            ],
        }

    @mcp.tool(annotations=READ_ONLY)
    async def list_problems(level: Level | None = None, stage: str | None = None) -> dict[str, Any]:
        """Every node that is currently failed, grouped by stage.

        Use this first to answer "what is stuck right now?".
        """
        failed = await _call(api, "/api/nodes", {"status": "failed", "level": level, "stage": stage})
        nodes = [_node_brief(n) for n in failed]
        racks = sorted({n["rack_id"] for n in nodes if n["rack_id"]})
        return {
            "failed_count": len(nodes),
            "by_stage": dict(Counter(n["stage"] for n in nodes)),
            "affected_racks": racks,
            "nodes": nodes,
        }

    return mcp
