"""SP8+ — Local HTTP + WebSocket patchbay UI."""

from __future__ import annotations

import base64
import hashlib
import json
import logging
import struct
from importlib import resources
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import trio

logger = logging.getLogger("networkwire.ui")

_MAX_HEADER = 65536
_MAX_BODY = 1 << 20  # 1 MiB — reject malicious Content-Length
_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
_STATIC_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
}


def _static_root() -> Path:
    try:
        return Path(str(resources.files("networkwire.ui").joinpath("static")))
    except Exception:  # noqa: BLE001
        return Path(__file__).parent / "static"


def _read_static(name: str) -> bytes | None:
    path = _static_root() / name
    if not path.is_file():
        return None
    return path.read_bytes()


def _topology_payload(node: Any) -> dict[str, Any]:
    return {
        **node.info(),
        "peers": node.list_peers(),
        "links": [lnk.to_dict() for lnk in node.list_links()],
    }


async def _read_http_request(
    stream: trio.SocketStream,
) -> tuple[str, str, dict[str, str], bytes]:
    buf = b""
    while b"\r\n\r\n" not in buf and len(buf) < _MAX_HEADER:
        chunk = await stream.receive_some(4096)
        if not chunk:
            break
        buf += chunk
    head, _, body = buf.partition(b"\r\n\r\n")
    lines = head.decode("latin1").split("\r\n")
    req = lines[0] if lines else "GET / HTTP/1.1"
    parts = req.split(" ")
    method = parts[0] if parts else "GET"
    path = parts[1] if len(parts) > 1 else "/"
    headers: dict[str, str] = {}
    content_length = 0
    for line in lines[1:]:
        if ":" not in line:
            continue
        key, val = line.split(":", 1)
        headers[key.strip().lower()] = val.strip()
        if key.strip().lower() == "content-length":
            try:
                content_length = int(val.strip())
            except ValueError as err:
                raise ValueError("invalid Content-Length") from err
    if content_length < 0 or content_length > _MAX_BODY:
        raise ValueError("Content-Length exceeds limit")
    while len(body) < content_length:
        need = content_length - len(body)
        chunk = await stream.receive_some(min(need, 65536))
        if not chunk:
            break
        body += chunk
    return method, path, headers, body


async def _send(
    stream: trio.SocketStream, status: int, body: bytes, content_type: str
) -> None:
    reason = {200: "OK", 404: "Not Found", 400: "Bad Request", 500: "Error"}.get(
        status, "OK"
    )
    headers = (
        f"HTTP/1.1 {status} {reason}\r\n"
        f"Content-Type: {content_type}\r\n"
        f"Content-Length: {len(body)}\r\n"
        "Connection: close\r\n\r\n"
    ).encode("latin1")
    await stream.send_all(headers + body)


def _is_websocket_upgrade(headers: dict[str, str]) -> bool:
    return (
        headers.get("upgrade", "").lower() == "websocket"
        and "upgrade" in headers.get("connection", "").lower()
        and bool(headers.get("sec-websocket-key"))
    )


async def _ws_handshake(stream: trio.SocketStream, headers: dict[str, str]) -> None:
    key = headers["sec-websocket-key"].encode("ascii")
    accept = base64.b64encode(hashlib.sha1(key + _WS_GUID.encode("ascii")).digest())
    resp = (
        b"HTTP/1.1 101 Switching Protocols\r\n"
        b"Upgrade: websocket\r\n"
        b"Connection: Upgrade\r\n"
        b"Sec-WebSocket-Accept: " + accept + b"\r\n\r\n"
    )
    await stream.send_all(resp)


async def _ws_send_text(stream: trio.SocketStream, text: str) -> None:
    payload = text.encode("utf-8")
    header = bytearray([0x81])  # FIN + text
    n = len(payload)
    if n < 126:
        header.append(n)
    elif n < 65536:
        header.append(126)
        header.extend(struct.pack("!H", n))
    else:
        header.append(127)
        header.extend(struct.pack("!Q", n))
    await stream.send_all(bytes(header) + payload)


async def _ws_recv_frame(stream: trio.SocketStream) -> tuple[int, bytes] | None:
    hdr = b""
    while len(hdr) < 2:
        chunk = await stream.receive_some(2 - len(hdr))
        if not chunk:
            return None
        hdr += chunk
    b0, b1 = hdr[0], hdr[1]
    opcode = b0 & 0x0F
    masked = bool(b1 & 0x80)
    length = b1 & 0x7F
    if length == 126:
        ext = b""
        while len(ext) < 2:
            chunk = await stream.receive_some(2 - len(ext))
            if not chunk:
                return None
            ext += chunk
        (length,) = struct.unpack("!H", ext)
    elif length == 127:
        ext = b""
        while len(ext) < 8:
            chunk = await stream.receive_some(8 - len(ext))
            if not chunk:
                return None
            ext += chunk
        (length,) = struct.unpack("!Q", ext)
    mask = b""
    if masked:
        while len(mask) < 4:
            chunk = await stream.receive_some(4 - len(mask))
            if not chunk:
                return None
            mask += chunk
    data = b""
    while len(data) < length:
        chunk = await stream.receive_some(min(65536, length - len(data)))
        if not chunk:
            return None
        data += chunk
    if masked:
        data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
    return opcode, data


async def _handle_websocket(stream: trio.SocketStream, node: Any) -> None:
    last_ver = -1

    async def push_loop() -> None:
        nonlocal last_ver
        while True:
            payload = _topology_payload(node)
            last_ver = int(payload.get("topology_version") or 0)
            await _ws_send_text(stream, json.dumps(payload))
            with trio.move_on_after(1.0):
                await node.wait_topology_change(last_ver)

    async def read_loop() -> None:
        while True:
            frame = await _ws_recv_frame(stream)
            if frame is None:
                return
            opcode, data = frame
            if opcode == 0x8:  # close
                return
            if opcode == 0x9:  # ping -> pong
                await stream.send_all(bytes([0x8A, len(data)]) + data)
            elif opcode == 0x1:
                try:
                    msg = json.loads(data.decode() or "{}")
                except json.JSONDecodeError:
                    continue
                # optional client commands (drag-link / unlink)
                op = msg.get("op")
                try:
                    if op == "link":
                        target = str(msg.get("target") or "")
                        peer, _, port_id = target.partition(":")
                        await node.link(
                            peer,
                            port_id,
                            local_bind=str(msg.get("local") or "tcp:127.0.0.1:0"),
                        )
                        node.bump_topology()
                    elif op == "unlink":
                        await node.unlink(str(msg.get("link_id") or ""))
                        node.bump_topology()
                except Exception as err:  # noqa: BLE001
                    await _ws_send_text(
                        stream, json.dumps({"error": str(err), "op": op})
                    )

    async with trio.open_nursery() as nursery:
        nursery.start_soon(push_loop)
        await read_loop()
        nursery.cancel_scope.cancel()


async def serve_ui(node: Any, host: str = "127.0.0.1", port: int = 8787) -> None:
    listeners = await trio.open_tcp_listeners(port, host=host)
    bound = listeners[0].socket.getsockname()
    logger.info("UI http://%s:%s/", bound[0], bound[1])
    print(f"ui=http://{bound[0]}:{bound[1]}/", flush=True)

    async def handle(stream: trio.SocketStream) -> None:
        try:
            method, path, headers, body = await _read_http_request(stream)
            parsed = urlparse(path)
            route = parsed.path
            if method == "GET" and route == "/ws/topology" and _is_websocket_upgrade(
                headers
            ):
                await _ws_handshake(stream, headers)
                await _handle_websocket(stream, node)
                return
            async with stream:
                if method == "GET" and route in ("/", "/index.html"):
                    data = _read_static("index.html") or b"missing index"
                    await _send(stream, 200, data, "text/html; charset=utf-8")
                elif method == "GET" and route.startswith("/static/"):
                    name = route[len("/static/") :]
                    if "/" in name or name.startswith("."):
                        await _send(stream, 404, b"not found", "text/plain")
                        return
                    data = _read_static(name)
                    if data is None:
                        await _send(stream, 404, b"not found", "text/plain")
                        return
                    ctype = _STATIC_TYPES.get(Path(name).suffix, "application/octet-stream")
                    await _send(stream, 200, data, ctype)
                elif method == "GET" and route == "/api/topology":
                    await _send(
                        stream,
                        200,
                        json.dumps(_topology_payload(node)).encode(),
                        "application/json",
                    )
                elif method == "POST" and route == "/api/link":
                    data = json.loads(body.decode() or "{}")
                    target = str(data.get("target") or "")
                    peer, _, port_id = target.partition(":")
                    link = await node.link(
                        peer,
                        port_id,
                        local_bind=str(data.get("local") or "tcp:127.0.0.1:0"),
                    )
                    node.bump_topology()
                    await _send(
                        stream,
                        200,
                        json.dumps(link.to_dict()).encode(),
                        "application/json",
                    )
                elif method == "POST" and route == "/api/unlink":
                    data = json.loads(body.decode() or "{}")
                    ok = await node.unlink(str(data.get("link_id") or ""))
                    node.bump_topology()
                    await _send(
                        stream,
                        200,
                        json.dumps({"ok": ok}).encode(),
                        "application/json",
                    )
                else:
                    await _send(stream, 404, b"not found", "text/plain")
        except Exception as err:  # noqa: BLE001
            logger.warning("UI handler error: %s", err)
            with trio.move_on_after(1):
                try:
                    await _send(stream, 500, str(err).encode(), "text/plain")
                except Exception:  # noqa: BLE001
                    pass
            await stream.aclose()

    try:
        async with trio.open_nursery() as nursery:
            for listener in listeners:

                async def loop(lst: trio.SocketListener = listener) -> None:
                    while True:
                        s = await lst.accept()
                        nursery.start_soon(handle, s)

                nursery.start_soon(loop)
    finally:
        for listener in listeners:
            await listener.aclose()
