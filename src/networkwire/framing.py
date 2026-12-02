"""Length-prefixed JSON frames for protocol handshakes."""

from __future__ import annotations

import json
import struct
from typing import Any, Protocol


class ByteStream(Protocol):
    async def receive_some(self, max_bytes: int) -> bytes: ...

    async def send_all(self, data: bytes) -> None: ...


class Libp2pStream(Protocol):
    async def read(self, n: int | None = None) -> bytes: ...

    async def write(self, data: bytes) -> None: ...


_HDR = struct.Struct(">I")
_MAX_FRAME = 1 << 20


async def _read_exact_libp2p(stream: Libp2pStream, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = await stream.read(n - len(buf))
        if not chunk:
            raise EOFError("stream closed while reading frame")
        buf.extend(chunk)
    return bytes(buf)


async def write_json_frame(stream: Libp2pStream, obj: dict[str, Any]) -> None:
    payload = json.dumps(obj, separators=(",", ":")).encode("utf-8")
    if len(payload) > _MAX_FRAME:
        raise ValueError("frame too large")
    await stream.write(_HDR.pack(len(payload)) + payload)


async def read_json_frame(stream: Libp2pStream) -> dict[str, Any]:
    header = await _read_exact_libp2p(stream, 4)
    (length,) = _HDR.unpack(header)
    if length > _MAX_FRAME:
        raise ValueError("frame length exceeds limit")
    payload = await _read_exact_libp2p(stream, length)
    obj = json.loads(payload.decode("utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("frame must be a JSON object")
    return obj
