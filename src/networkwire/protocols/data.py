"""`/networkwire/data/1.0.0` handshake helpers."""

from __future__ import annotations

from typing import Any

from libp2p.custom_types import TProtocol

from networkwire.framing import read_json_frame, write_json_frame

DATA_PROTOCOL = TProtocol("/networkwire/data/1.0.0")


async def send_link_request(stream: Any, req: dict[str, Any]) -> None:
    await write_json_frame(stream, req)


async def read_link_request(stream: Any) -> dict[str, Any]:
    return await read_json_frame(stream)


async def send_link_response(stream: Any, ok: bool, error: str | None = None) -> None:
    msg: dict[str, Any] = {"ok": ok}
    if error:
        msg["error"] = error
    await write_json_frame(stream, msg)


async def read_link_response(stream: Any) -> dict[str, Any]:
    return await read_json_frame(stream)
