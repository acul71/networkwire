"""stdio-out driver — spawn a local process and splice stdin/stdout to a libp2p stream."""

from __future__ import annotations

import json
import logging
import shlex
import subprocess

import trio
import trio.lowlevel
from libp2p.network.stream.exceptions import StreamEOF, StreamError
from libp2p.network.stream.net_stream import INetStream

logger = logging.getLogger("networkwire.drivers.stdio")

_CHUNK = 65536


def parse_argv(target: str) -> list[str]:
    """Parse expose target into argv (shell-like split or JSON string list)."""
    raw = (target or "").strip()
    if not raw:
        raise ValueError("stdio-out target command is empty")
    if raw.startswith("["):
        data = json.loads(raw)
        if not isinstance(data, list) or not all(isinstance(x, str) for x in data):
            raise ValueError("stdio-out JSON target must be a list of strings")
        if not data:
            raise ValueError("stdio-out argv list is empty")
        return list(data)
    return shlex.split(raw)


async def serve_stdio_out(argv: list[str], p2p: INetStream) -> None:
    """Run process for the lifetime of the data stream; bidirectional raw bytes."""
    proc = await trio.lowlevel.open_process(
        argv,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    assert proc.stdin is not None and proc.stdout is not None
    try:

        async def stdout_to_p2p() -> None:
            try:
                while True:
                    data = await proc.stdout.receive_some(_CHUNK)
                    if not data:
                        break
                    await p2p.write(data)
            except (
                StreamEOF,
                StreamError,
                trio.BrokenResourceError,
                trio.ClosedResourceError,
            ):
                pass
            finally:
                with trio.move_on_after(1):
                    await p2p.close()

        async def p2p_to_stdin() -> None:
            try:
                while True:
                    data = await p2p.read(_CHUNK)
                    if not data:
                        break
                    await proc.stdin.send_all(data)
            except (
                StreamEOF,
                StreamError,
                trio.BrokenResourceError,
                trio.ClosedResourceError,
            ):
                pass
            finally:
                with trio.move_on_after(1):
                    await proc.stdin.aclose()

        async with trio.open_nursery() as nursery:
            nursery.start_soon(stdout_to_p2p)
            nursery.start_soon(p2p_to_stdin)
    finally:
        with trio.move_on_after(2):
            await proc.wait()
        if proc.returncode is None:
            proc.kill()
            with trio.move_on_after(1):
                await proc.wait()
        logger.debug("stdio-out exited argv=%s code=%s", argv, proc.returncode)
