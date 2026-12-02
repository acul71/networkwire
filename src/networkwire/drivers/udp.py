"""SP4 — Length-prefixed UDP over libp2p streams."""

from __future__ import annotations

import logging
import struct

import trio
from libp2p.network.stream.exceptions import StreamEOF, StreamError
from libp2p.network.stream.net_stream import INetStream

logger = logging.getLogger("networkwire.udp")

_HDR = struct.Struct(">H")
_MAX = 65535


async def _read_exact(stream: INetStream, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = await stream.read(n - len(buf))
        if not chunk:
            raise EOFError("udp frame truncated")
        buf.extend(chunk)
    return bytes(buf)


async def splice_udp_local_to_p2p(
    sock: trio.socket.SocketType, p2p: INetStream, peer_addr: tuple
) -> None:
    """Bridge: UDP datagrams <-> length-prefixed frames on p2p stream."""

    async def udp_to_p2p() -> None:
        try:
            while True:
                data, _addr = await sock.recvfrom(65535)
                if len(data) > _MAX:
                    continue
                await p2p.write(_HDR.pack(len(data)) + data)
        except (
            StreamEOF,
            StreamError,
            trio.BrokenResourceError,
            trio.ClosedResourceError,
            OSError,
        ):
            pass
        finally:
            with trio.move_on_after(1):
                await p2p.close()

    async def p2p_to_udp() -> None:
        try:
            while True:
                header = await _read_exact(p2p, 2)
                (length,) = _HDR.unpack(header)
                payload = await _read_exact(p2p, length) if length else b""
                await sock.sendto(payload, peer_addr)
        except (
            StreamEOF,
            StreamError,
            EOFError,
            trio.BrokenResourceError,
            trio.ClosedResourceError,
            OSError,
        ):
            pass
        finally:
            with trio.move_on_after(1):
                sock.close()

    async with trio.open_nursery() as nursery:
        nursery.start_soon(udp_to_p2p)
        nursery.start_soon(p2p_to_udp)


async def serve_udp_out(
    target_host: str, target_port: int, p2p: INetStream
) -> None:
    """Provider side: libp2p stream <-> remote UDP host:port."""
    sock = trio.socket.socket(trio.socket.AF_INET, trio.socket.SOCK_DGRAM)
    peer_addr = (target_host, target_port)
    try:
        await splice_udp_local_to_p2p(sock, p2p, peer_addr)
    finally:
        sock.close()


async def serve_udp_in_listener(
    bind_host: str,
    bind_port: int,
    open_stream,
) -> tuple[str, int, trio.CancelScope]:
    """
    Client side helper: bind UDP, for each 'session' we use first peer as sticky.
    Returns bound host, port, and a cancel scope owner via nursery start by caller.
    """
    sock = trio.socket.socket(trio.socket.AF_INET, trio.socket.SOCK_DGRAM)
    await sock.bind((bind_host, bind_port))
    bound = sock.getsockname()
    return sock, bound[0], int(bound[1])
