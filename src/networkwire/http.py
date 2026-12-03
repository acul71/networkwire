"""SP6+ — httpx transport for nw://mesh/<peer_id>/<port_id>/... via daemon IPC."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlparse

import httpx

from networkwire.ipc_sync import ipc_call_sync

logger = logging.getLogger("networkwire.http")


def _parse_nw_url(url: str) -> tuple[str, str, str, str]:
    """
    Parse nw://mesh/<peer_id>/<port_id>/optional/path?query

    PeerID must live in the path (httpx lowercases URL hosts).
    """
    parsed = urlparse(url)
    if parsed.scheme != "nw":
        raise ValueError(f"expected nw:// URL, got {parsed.scheme!r}")
    parts = [unquote(p) for p in (parsed.path or "/").split("/") if p]
    if len(parts) < 2:
        raise ValueError(
            "nw URL must be nw://mesh/<peer_id>/<port_id>/... "
            f"(got {url!r})"
        )
    peer, port_id = parts[0], parts[1]
    rest = (
        "/" + "/".join(quote(p, safe="") for p in parts[2:]) if len(parts) > 2 else "/"
    )
    return peer, port_id, rest, parsed.query or ""


class NetworkWireTransport(httpx.AsyncBaseTransport):
    """
    Daemon-assisted transport: auto `link` over IPC, then HTTP to local_endpoint.

    Mount on the client::

        transport = NetworkWireTransport(ipc_path)
        async with httpx.AsyncClient(mounts={\"nw://\": transport}) as client:
            await client.get(\"nw://mesh/<peer_id>/<port_id>/\")

    Does not open a second in-process libp2p host — same ACL path as nwctl link.
    """

    def __init__(
        self,
        ipc_path: Path | str,
        *,
        local_bind: str = "tcp:127.0.0.1:0",
        inner: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._ipc = Path(ipc_path)
        self._local_bind = local_bind
        self._inner = inner or httpx.AsyncHTTPTransport()
        self._wires: dict[tuple[str, str], dict[str, str]] = {}

    def _ensure_wire(self, peer: str, port_id: str) -> dict[str, str]:
        key = (peer, port_id)
        if key in self._wires:
            return self._wires[key]
        result = ipc_call_sync(
            self._ipc,
            "link",
            {
                "target": f"{peer}:{port_id}",
                "local": self._local_bind,
            },
        )
        wire = {
            "link_id": str(result["link_id"]),
            "local_endpoint": str(result["local_endpoint"]),
        }
        self._wires[key] = wire
        logger.debug(
            "nw transport linked %s:%s -> %s", peer, port_id, wire["local_endpoint"]
        )
        return wire

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        if request.url.scheme != "nw":
            return await self._inner.handle_async_request(request)
        peer, port_id, rest, q = _parse_nw_url(str(request.url))
        wire = self._ensure_wire(peer, port_id)
        host, _, port = wire["local_endpoint"].partition(":")
        target = f"http://{host}:{port}{rest}"
        if q:
            target = f"{target}?{q}"
        new_headers = [
            (k, v) for k, v in request.headers.raw if k.lower() not in (b"host",)
        ]
        content = await request.aread()
        new_req = httpx.Request(
            method=request.method,
            url=target,
            headers=new_headers,
            content=content,
            extensions=request.extensions,
        )
        return await self._inner.handle_async_request(new_req)

    async def aclose(self) -> None:
        for wire in list(self._wires.values()):
            try:
                ipc_call_sync(self._ipc, "unlink", {"link_id": wire["link_id"]})
            except Exception as err:  # noqa: BLE001
                logger.debug("unlink on aclose failed: %s", err)
        self._wires.clear()
        await self._inner.aclose()


def async_client(ipc_path: Path | str, **kwargs: Any) -> httpx.AsyncClient:
    """httpx.AsyncClient with nw:// mount and NetworkWireTransport."""
    transport = NetworkWireTransport(ipc_path)
    mounts = dict(kwargs.pop("mounts", {}) or {})
    mounts["nw://"] = transport
    client = httpx.AsyncClient(mounts=mounts, **kwargs)
    # stash for aclose of wires
    client._nw_transport = transport  # type: ignore[attr-defined]
    return client
