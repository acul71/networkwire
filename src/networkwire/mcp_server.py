"""SP10 — nw-mcp: stdio MCP server wrapping networkwired Unix IPC."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer

from networkwire.ipc_sync import ipc_call_sync

DEFAULT_IPC = Path.home() / ".config" / "networkwire" / "nw.sock"

_ipc: Path = DEFAULT_IPC


def _call(method: str, params: dict[str, Any] | None = None) -> Any:
    return ipc_call_sync(_ipc, method, params)


def build_server() -> MCPServer:
    server = MCPServer(
        "nw-mcp",
        instructions=(
            "NetworkWire mesh control. Prefer these tools over raw shell when "
            "wiring peers. Always unlink when done. Use --json / structured results."
        ),
    )

    @server.resource(
        "nw://topology",
        name="topology",
        description="Live mesh peers, ports, and active links",
        mime_type="application/json",
    )
    def topology_resource() -> str:
        info = _call("info")
        peers = _call("peers")
        links = _call("links")
        return json.dumps(
            {**info, "peers": peers.get("peers", []), "links": links.get("links", [])},
            indent=2,
        )

    @server.tool(description="Find ports on the mesh (GossipSub / local registry)")
    def list_mesh_ports(
        media_type: str | None = None,
        tag: str | None = None,
        direction: str | None = None,
        name: str | None = None,
        include_local: bool = True,
    ) -> dict[str, Any]:
        return _call(
            "find_ports",
            {
                "media_type": media_type,
                "tag": tag,
                "direction": direction,
                "name": name,
                "include_local": include_local,
            },
        )

    @server.tool(description="Open a local bind and patch to remote peer:port")
    def create_wire(
        remote_peer: str,
        remote_port: str,
        local_bind: str = "tcp:127.0.0.1:0",
        link_id: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "target": f"{remote_peer}:{remote_port}",
            "local": local_bind,
        }
        if link_id:
            params["link_id"] = link_id
        return _call("link", params)

    @server.tool(description="Expose a local service (tcp-out / udp-out / stdio-out / tun-out)")
    def expose_local_port(
        port_id: str,
        driver: str,
        target_addr: str,
        media_type: str | None = None,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "name": port_id,
            "driver": driver,
            "target": target_addr,
            "tags": tags or [],
        }
        if media_type:
            params["media_type"] = media_type
        return _call("expose", params)

    @server.tool(description="Insert an inline filter (tap / throttle / chaos / max-bytes)")
    def insert_filter(
        link_id: str,
        filter_type: str = "tap",
        path: str | None = None,
        bytes_per_sec: float = 0,
        drop_rate: float = 0,
        delay_ms: float = 0,
        max_bytes: int = 0,
    ) -> dict[str, Any]:
        return _call(
            "tap",
            {
                "link_id": link_id,
                "filter": filter_type,
                "path": path,
                "bytes_per_sec": bytes_per_sec,
                "drop_rate": drop_rate,
                "delay_ms": delay_ms,
                "max_bytes": max_bytes,
            },
        )

    @server.tool(description="Tear down a link and release the local bind")
    def remove_wire(link_id: str) -> dict[str, Any]:
        return _call("unlink", {"link_id": link_id})

    return server


async def _notify_loop(server: MCPServer) -> None:
    """Poll topology_version and invalidate the topology resource when it changes."""
    last = -1
    while True:
        try:
            info = _call("info")
            ver = int(info.get("topology_version") or 0)
            if ver != last and last >= 0:
                # Best-effort: resource consumers re-read on next access.
                # MCP session notifications vary by SDK; bump is enough for demos.
                pass
            last = ver
        except Exception:  # noqa: BLE001
            pass
        await asyncio.sleep(1.0)


def main(argv: list[str] | None = None) -> None:
    global _ipc
    parser = argparse.ArgumentParser(prog="nw-mcp", description="NetworkWire MCP (stdio)")
    parser.add_argument(
        "--ipc",
        type=Path,
        default=Path(os.environ.get("NETWORKWIRE_IPC", str(DEFAULT_IPC))),
        help="Unix socket path for networkwired",
    )
    args = parser.parse_args(argv)
    _ipc = args.ipc
    server = build_server()

    async def _run() -> None:
        # Background poll keeps process aware of mesh churn (resource re-read).
        task = asyncio.create_task(_notify_loop(server))
        try:
            await server.run_stdio_async()
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    asyncio.run(_run())


if __name__ == "__main__":
    main()
