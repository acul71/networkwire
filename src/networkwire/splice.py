"""Bidirectional byte pumps between libp2p and local TCP streams."""

from __future__ import annotations

import logging
from typing import Any

import trio
from libp2p.network.stream.exceptions import StreamEOF, StreamError
from libp2p.network.stream.net_stream import INetStream

logger = logging.getLogger("networkwire.splice")

_CHUNK = 65536


async def _pump_tcp_to_p2p(
    tcp: trio.SocketStream, p2p: INetStream, filt: Any | None
) -> None:
    try:
        while True:
            data = await tcp.receive_some(_CHUNK)
            if not data:
                break
            if filt is not None:
                data = await filt.process(data)
                if data is None:
                    if getattr(filt, "exhausted", False):
                        break
                    continue
            await p2p.write(data)
    except (StreamEOF, StreamError, trio.BrokenResourceError, trio.ClosedResourceError):
        pass
    finally:
        with trio.move_on_after(1):
            await p2p.close()


async def _pump_p2p_to_tcp(
    p2p: INetStream, tcp: trio.SocketStream, filt: Any | None
) -> None:
    try:
        while True:
            data = await p2p.read(_CHUNK)
            if not data:
                break
            if filt is not None:
                data = await filt.process(data)
                if data is None:
                    if getattr(filt, "exhausted", False):
                        break
                    continue
            await tcp.send_all(data)
    except (StreamEOF, StreamError, trio.BrokenResourceError, trio.ClosedResourceError):
        pass
    finally:
        with trio.move_on_after(1):
            await tcp.aclose()


async def splice(
    tcp: trio.SocketStream,
    p2p: INetStream,
    *,
    filter_chain: Any | None = None,
) -> None:
    """Run until either side closes; optional SP7 filter chain on both directions."""
    async with trio.open_nursery() as nursery:
        nursery.start_soon(_pump_tcp_to_p2p, tcp, p2p, filter_chain)
        nursery.start_soon(_pump_p2p_to_tcp, p2p, tcp, filter_chain)
