"""SP5 — Linux TUN framing over libp2p streams (requires CAP_NET_ADMIN)."""

from __future__ import annotations

import logging
import os
import struct
from pathlib import Path

import trio
from libp2p.network.stream.exceptions import StreamEOF, StreamError
from libp2p.network.stream.net_stream import INetStream

logger = logging.getLogger("networkwire.tun")

TUNSETIFF = 0x400454CA
IFF_TUN = 0x0001
IFF_NO_PI = 0x1000
_HDR = struct.Struct(">H")


def open_tun(name: str = "nw0") -> tuple[int, str]:
    """Open a TUN device; returns (fd, iface_name). Linux only."""
    if not Path("/dev/net/tun").exists():
        raise RuntimeError("/dev/net/tun missing — TUN unsupported on this host")
    fd = os.open("/dev/net/tun", os.O_RDWR)
    ifr = struct.pack("16sH", name.encode()[:16], IFF_TUN | IFF_NO_PI)
    import fcntl

    ifname = fcntl.ioctl(fd, TUNSETIFF, ifr)
    iface = ifname[:16].split(b"\x00", 1)[0].decode()
    return fd, iface


async def splice_tun(fd: int, p2p: INetStream) -> None:
    """Bidirectional: TUN packets <-> length-prefixed frames."""

    async def tun_to_p2p() -> None:
        try:
            while True:
                data = await trio.to_thread.run_sync(os.read, fd, 65535)
                if not data:
                    break
                if len(data) > 65535:
                    continue
                await p2p.write(_HDR.pack(len(data)) + data)
        except (StreamEOF, StreamError, OSError, trio.BrokenResourceError):
            pass
        finally:
            with trio.move_on_after(1):
                await p2p.close()

    async def p2p_to_tun() -> None:
        try:
            while True:
                hdr = await _read_exact(p2p, 2)
                (n,) = _HDR.unpack(hdr)
                payload = await _read_exact(p2p, n) if n else b""
                await trio.to_thread.run_sync(os.write, fd, payload)
        except (StreamEOF, StreamError, EOFError, OSError, trio.BrokenResourceError):
            pass
        finally:
            with trio.move_on_after(1):
                os.close(fd)

    async with trio.open_nursery() as nursery:
        nursery.start_soon(tun_to_p2p)
        nursery.start_soon(p2p_to_tun)


async def _read_exact(stream: INetStream, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = await stream.read(n - len(buf))
        if not chunk:
            raise EOFError("tun frame truncated")
        buf.extend(chunk)
    return bytes(buf)
