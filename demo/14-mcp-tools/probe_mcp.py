#!/usr/bin/env python3
"""Exercise nw-mcp tools against a running daemon (demo 14)."""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main() -> None:
    ipc = Path(sys.argv[1])
    peer_b = sys.argv[2]
    out_path = Path(sys.argv[3])
    py = sys.executable

    params = StdioServerParameters(
        command=py,
        args=["-m", "networkwire.mcp_server", "--ipc", str(ipc)],
    )
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = sorted(t.name for t in tools.tools)
            ports = await session.call_tool(
                "list_mesh_ports",
                {"name": "echo-http", "include_local": False},
            )
            wire = await session.call_tool(
                "create_wire",
                {
                    "remote_peer": peer_b,
                    "remote_port": "echo-http",
                    "local_bind": "tcp:127.0.0.1:0",
                },
            )
            topo = await session.read_resource("nw://topology")

    def _text(result) -> str:
        # CallToolResult / ReadResourceResult content extraction
        parts = getattr(result, "content", None) or []
        chunks = []
        for p in parts:
            t = getattr(p, "text", None)
            if t:
                chunks.append(t)
        return "\n".join(chunks) if chunks else json.dumps(result, default=str)

    ports_txt = _text(ports)
    wire_txt = _text(wire)
    # topology may be list of contents
    if hasattr(topo, "contents"):
        topo_txt = "\n".join(getattr(c, "text", "") or "" for c in topo.contents)
    else:
        topo_txt = _text(topo)

    payload = {
        "tools": names,
        "list_mesh_ports": ports_txt,
        "create_wire": wire_txt,
        "topology_snippet": topo_txt[:500],
    }
    out_path.write_text(json.dumps(payload, indent=2))
    need = {
        "list_mesh_ports",
        "create_wire",
        "expose_local_port",
        "insert_filter",
        "remove_wire",
    }
    ok_tools = need.issubset(set(names))
    ok_wire = "local_endpoint" in wire_txt or "link_id" in wire_txt
    print(f"tools_ok={ok_tools}")
    print(f"wire_ok={ok_wire}")
    print(f"tool_names={names}")
    if not (ok_tools and ok_wire):
        raise SystemExit(1)


if __name__ == "__main__":
    asyncio.run(main())
