# MCP Server

Read-only [MCP](https://modelcontextprotocol.io) tools over the backend, so any MCP client
(Claude Desktop, Cursor, the in-app agent later) can ask about the production line.

| Tool | Answers |
|---|---|
| `list_work_orders(level?, project_id?)` | Which work orders exist, how many units are checked in |
| `get_rack_status(rack_id)` | One L11 rack: stage, status, nodes per stage, failed nodes |
| `get_node_status(node)` | One node by id (`R03-N07`) or serial (`SN-DEMO-0001`), with stage history |
| `list_problems(level?, stage?)` | Every failed node right now, grouped by stage and rack |

Every tool is annotated `readOnlyHint: true`. There is no tool that changes anything
(AGENTS.md §5.2). Firmware *proposals* arrive in W6 as a separate propose-only tool.

## Run

Start the simulator and backend first (see `backend/README.md`), then:

```bash
uv pip install -e mcp_server
BACKEND_URL=http://127.0.0.1:8000 .venv/bin/python -m ops_mcp          # stdio
BACKEND_URL=http://127.0.0.1:8000 .venv/bin/python -m ops_mcp --http   # http://127.0.0.1:8002/mcp
```

## Claude Desktop

Add to `~/Library/Application Support/Claude/claude_desktop_config.json`
(replace `<repo>` with the absolute path of this repo):

```json
{
  "mcpServers": {
    "ai-server-test-monitor": {
      "command": "<repo>/.venv/bin/python",
      "args": ["-m", "ops_mcp"],
      "env": { "BACKEND_URL": "http://127.0.0.1:8000" }
    }
  }
}
```

Restart Claude Desktop, then ask: *"Which racks are stuck, and on which node?"*

## Tests

`pytest mcp_server/tests` runs the tools against the real backend and simulator in-process.
