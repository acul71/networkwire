"""Local JSON-line IPC for nwctl ↔ networkwired."""

from __future__ import annotations

import json
import logging
import socket
from pathlib import Path
from typing import Any, Awaitable, Callable

import trio

from networkwire.node import WireNode

logger = logging.getLogger("networkwire.ipc")

Handler = Callable[[WireNode, dict[str, Any]], Awaitable[Any]]


async def _read_line(stream: trio.SocketStream) -> bytes | None:
    buf = bytearray()
    while True:
        chunk = await stream.receive_some(1)
        if not chunk:
            return None if not buf else bytes(buf)
        if chunk == b"\n":
            return bytes(buf)
        buf.extend(chunk)
        if len(buf) > 1_000_000:
            raise ValueError("IPC line too long")


async def _write_json(stream: trio.SocketStream, obj: dict[str, Any]) -> None:
    data = json.dumps(obj, separators=(",", ":")).encode("utf-8") + b"\n"
    await stream.send_all(data)


async def handle_request(node: WireNode, req: dict[str, Any]) -> dict[str, Any]:
    method = str(req.get("method") or "")
    req_id = req.get("id")
    params = req.get("params") if "params" in req else {}

    try:
        if params is None:
            params = {}
        if not isinstance(params, dict):
            raise ValueError("params must be an object")
        if method == "info":
            result = node.info()
        elif method == "peers":
            result = {"peers": node.list_peers()}
        elif method == "list_ports":
            result = {"ports": [p.to_dict() for p in node.ports.list_ports()]}
        elif method == "find_ports":
            result = {
                "ports": node.find_ports(
                    media_type=params.get("media_type"),
                    tag=params.get("tag"),
                    direction=params.get("direction"),
                    name=params.get("name"),
                    include_local=bool(params.get("include_local", True)),
                )
            }
        elif method == "expose":
            media = params.get("media_type")
            port = await node.expose(
                str(params["name"]),
                driver=str(params.get("driver") or "tcp-out"),
                target=str(params["target"]),
                media_type=(str(media) if media else None),
                tags=list(params.get("tags") or []),
            )
            result = port.to_dict()
        elif method == "unexpose":
            ok = await node.unexpose(str(params["name"]))
            result = {"removed": ok}
        elif method == "dial":
            result = await node.dial_multiaddr(str(params["multiaddr"]))
        elif method == "link":
            target = str(params["target"])  # peer:port
            if ":" not in target:
                raise ValueError("target must be peer_id:port_id")
            peer, _, port_id = target.partition(":")
            link = await node.link(
                peer,
                port_id,
                local_bind=str(params.get("local") or "tcp:127.0.0.1:0"),
                link_id=params.get("link_id"),
            )
            result = link.to_dict()
        elif method == "unlink":
            ok = await node.unlink(str(params["link_id"]))
            result = {"unlinked": ok}
        elif method == "links":
            result = {"links": [lnk.to_dict() for lnk in node.list_links()]}
        elif method == "allowlist_add":
            node.allowlist.add(str(params["peer_id"]))
            result = {"allowlist": node.allowlist.as_list()}
        elif method == "acl_set":
            result = node.acl_set(
                str(params["port_id"]), list(params.get("peers") or [])
            )
        elif method == "grant":
            ttl = params.get("ttl_secs")
            result = node.grant(
                str(params["port_id"]),
                str(params["peer_id"]),
                ttl_secs=(float(ttl) if ttl is not None else None),
            )
        elif method == "audit":
            result = {"entries": node.audit.recent(int(params.get("n") or 50))}
        elif method == "tap":
            result = await node.insert_filter(
                str(params["link_id"]),
                str(params.get("filter") or "tap"),
                path=params.get("path"),
                bytes_per_sec=float(params.get("bytes_per_sec") or 0),
                drop_rate=float(params.get("drop_rate") or 0),
                delay_ms=float(params.get("delay_ms") or 0),
                max_bytes=int(params.get("max_bytes") or 0),
            )
        elif method == "clear_filters":
            result = {"cleared": await node.clear_filters(str(params["link_id"]))}
        elif method == "scene_save":
            result = node.scene_save(str(params["name"]))
        elif method == "scene_load":
            result = await node.scene_load(str(params["name"]))
        elif method == "scene_list":
            result = {"scenes": node.scenes.list_scenes()}
        elif method == "scene_delete":
            result = {"deleted": node.scenes.delete(str(params["name"]))}
        else:
            raise ValueError(f"unknown method: {method}")
        return {"id": req_id, "ok": True, "result": result}
    except Exception as err:  # noqa: BLE001
        logger.warning("IPC %s failed: %s", method, err)
        return {"id": req_id, "ok": False, "error": str(err)}


async def _client_handler(node: WireNode, stream: trio.SocketStream) -> None:
    async with stream:
        while True:
            raw = await _read_line(stream)
            if raw is None:
                return
            line = raw.decode("utf-8").strip()
            if not line:
                continue
            try:
                req = json.loads(line)
                if not isinstance(req, dict):
                    raise ValueError("request must be object")
            except Exception as err:  # noqa: BLE001
                await _write_json(
                    stream, {"id": None, "ok": False, "error": f"bad json: {err}"}
                )
                continue
            resp = await handle_request(node, req)
            await _write_json(stream, resp)


async def serve_ipc(node: WireNode, ipc_path: Path) -> None:
    """Serve Unix-domain IPC until cancelled."""
    if ipc_path.exists():
        ipc_path.unlink()
    ipc_path.parent.mkdir(parents=True, exist_ok=True)

    sock = trio.socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    await sock.bind(str(ipc_path))
    sock.listen(64)
    listener = trio.SocketListener(sock)
    logger.info("IPC listening on %s", ipc_path)
    try:
        async with trio.open_nursery() as nursery:

            async def _loop() -> None:
                while True:
                    stream = await listener.accept()
                    nursery.start_soon(_client_handler, node, stream)

            nursery.start_soon(_loop)
    finally:
        await listener.aclose()
        if ipc_path.exists():
            ipc_path.unlink()


async def ipc_call(ipc_path: Path, method: str, params: dict[str, Any] | None = None) -> Any:
    stream = await trio.open_unix_socket(str(ipc_path))
    async with stream:
        req = {"id": 1, "method": method, "params": params or {}}
        await _write_json(stream, req)
        raw = await _read_line(stream)
        if raw is None:
            raise RuntimeError("daemon closed IPC without response")
        resp = json.loads(raw.decode("utf-8"))
        if not resp.get("ok"):
            raise RuntimeError(resp.get("error") or "IPC error")
        return resp.get("result")
