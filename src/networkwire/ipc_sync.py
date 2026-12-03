"""Synchronous Unix IPC client (for asyncio MCP / httpx helpers)."""

from __future__ import annotations

import json
import socket
from pathlib import Path
from typing import Any


def ipc_call_sync(
    ipc_path: Path | str, method: str, params: dict[str, Any] | None = None
) -> Any:
    path = str(ipc_path)
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.connect(path)
        req = json.dumps(
            {"id": 1, "method": method, "params": params or {}},
            separators=(",", ":"),
        ).encode("utf-8") + b"\n"
        sock.sendall(req)
        buf = bytearray()
        while b"\n" not in buf:
            chunk = sock.recv(4096)
            if not chunk:
                raise RuntimeError("daemon closed IPC without response")
            buf.extend(chunk)
            if len(buf) > 1_000_000:
                raise ValueError("IPC response too long")
        line = bytes(buf).split(b"\n", 1)[0]
        resp = json.loads(line.decode("utf-8"))
        if not resp.get("ok"):
            raise RuntimeError(resp.get("error") or "IPC error")
        return resp.get("result")
    finally:
        sock.close()
