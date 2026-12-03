"""SP8 — Local HTTP patchbay UI (poll-based topology)."""

from __future__ import annotations

import json
import logging
from importlib import resources
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import trio

logger = logging.getLogger("networkwire.ui")

_MAX_HEADER = 65536
_MAX_BODY = 1 << 20  # 1 MiB — reject malicious Content-Length


def _read_index() -> bytes:
    try:
        return (
            resources.files("networkwire.ui")
            .joinpath("static/index.html")
            .read_bytes()
        )
    except Exception:  # noqa: BLE001
        path = Path(__file__).parent / "static" / "index.html"
        return path.read_bytes()


async def _read_http_request(stream: trio.SocketStream) -> tuple[str, str, bytes]:
    buf = b""
    while b"\r\n\r\n" not in buf and len(buf) < _MAX_HEADER:
        chunk = await stream.receive_some(4096)
        if not chunk:
            break
        buf += chunk
    head, _, body = buf.partition(b"\r\n\r\n")
    lines = head.decode("latin1").split("\r\n")
    req = lines[0] if lines else "GET / HTTP/1.1"
    method, path, *_ = req.split(" ")
    content_length = 0
    for line in lines[1:]:
        if line.lower().startswith("content-length:"):
            try:
                content_length = int(line.split(":", 1)[1].strip())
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
    return method, path, body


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


async def serve_ui(node: Any, host: str = "127.0.0.1", port: int = 8787) -> None:
    index = _read_index()
    listeners = await trio.open_tcp_listeners(port, host=host)
    bound = listeners[0].socket.getsockname()
    logger.info("UI http://%s:%s/", bound[0], bound[1])
    print(f"ui=http://{bound[0]}:{bound[1]}/", flush=True)

    async def handle(stream: trio.SocketStream) -> None:
        async with stream:
            try:
                method, path, body = await _read_http_request(stream)
                parsed = urlparse(path)
                route = parsed.path
                if method == "GET" and route in ("/", "/index.html"):
                    await _send(stream, 200, index, "text/html; charset=utf-8")
                elif method == "GET" and route == "/api/topology":
                    payload = {
                        **node.info(),
                        "peers": node.list_peers(),
                        "links": [lnk.to_dict() for lnk in node.list_links()],
                    }
                    await _send(
                        stream,
                        200,
                        json.dumps(payload).encode(),
                        "application/json",
                    )
                elif method == "POST" and route == "/api/link":
                    data = json.loads(body.decode() or "{}")
                    target = str(data.get("target") or "")
                    peer, _, port_id = target.partition(":")
                    link = await node.link(
                        peer, port_id, local_bind=str(data.get("local") or "tcp:127.0.0.1:0")
                    )
                    await _send(
                        stream,
                        200,
                        json.dumps(link.to_dict()).encode(),
                        "application/json",
                    )
                else:
                    await _send(stream, 404, b"not found", "text/plain")
            except Exception as err:  # noqa: BLE001
                logger.warning("UI handler error: %s", err)
                with trio.move_on_after(1):
                    await _send(stream, 500, str(err).encode(), "text/plain")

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
