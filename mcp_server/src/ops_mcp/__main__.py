"""Start the MCP server.

stdio (Claude Desktop / Cursor):     python -m ops_mcp
Streamable HTTP on 127.0.0.1:8002:   python -m ops_mcp --http

BACKEND_URL defaults to http://127.0.0.1:8000.
"""

from __future__ import annotations

import argparse
import os

from .backend_api import HttpBackend
from .server import build_server


def main() -> None:
    parser = argparse.ArgumentParser(prog="ops-mcp")
    parser.add_argument("--http", action="store_true", help="serve streamable HTTP instead of stdio")
    parser.add_argument("--port", type=int, default=8002)
    args = parser.parse_args()

    server = build_server(HttpBackend(os.getenv("BACKEND_URL", "http://127.0.0.1:8000")))
    if args.http:
        server.run("streamable-http", host="127.0.0.1", port=args.port)
    else:
        server.run("stdio")


if __name__ == "__main__":
    main()
