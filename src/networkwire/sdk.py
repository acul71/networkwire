"""SP6 — Embeddable WireNode SDK (in-process ports)."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

import trio

logger = logging.getLogger("networkwire.sdk")


@dataclass
class MemoryStream:
    """In-memory duplex for tests / in-process wiring."""

    _out: trio.MemorySendChannel[bytes]
    _in: trio.MemoryReceiveChannel[bytes]

    async def write(self, data: bytes) -> None:
        await self._out.send(data)

    async def read(self, n: int | None = None) -> bytes:
        return await self._in.receive()

    async def aclose(self) -> None:
        await self._out.aclose()
        await self._in.aclose()


def paired_streams() -> tuple[MemoryStream, MemoryStream]:
    a_s, a_r = trio.open_memory_channel[bytes](32)
    b_s, b_r = trio.open_memory_channel[bytes](32)
    return MemoryStream(a_s, b_r), MemoryStream(b_s, a_r)


@dataclass
class InputPort:
    name: str
    media: str = "application/octet-stream"
    _connections: trio.MemoryReceiveChannel[MemoryStream] | None = None
    _send: trio.MemorySendChannel[MemoryStream] | None = None

    def __post_init__(self) -> None:
        self._send, self._connections = trio.open_memory_channel[MemoryStream](8)

    async def connections(self) -> AsyncIterator[MemoryStream]:
        assert self._connections is not None
        async for stream in self._connections:
            yield stream

    async def accept(self, stream: MemoryStream) -> None:
        assert self._send is not None
        await self._send.send(stream)


@dataclass
class OutputPort:
    name: str
    media: str = "application/octet-stream"
    _subscribers: list[MemoryStream] = field(default_factory=list)

    def subscribe(self, stream: MemoryStream) -> None:
        self._subscribers.append(stream)

    async def broadcast(self, data: bytes) -> None:
        dead: list[MemoryStream] = []
        for s in self._subscribers:
            try:
                await s.write(data)
            except Exception:  # noqa: BLE001
                dead.append(s)
        for s in dead:
            self._subscribers.remove(s)

    async def broadcast_json(self, obj: Any) -> None:
        await self.broadcast(json.dumps(obj).encode("utf-8") + b"\n")


@dataclass
class MockProducerPort:
    """Test helper: feeds bytes into an InputPort."""

    async def feed(self, port: InputPort, chunks: list[bytes]) -> None:
        local, remote = paired_streams()
        await port.accept(remote)
        for c in chunks:
            await local.write(c)
        await local.aclose()


class EmbeddableNode:
    """Lightweight in-process node without libp2p (unit tests / local graphs)."""

    def __init__(self, name: str = "embed") -> None:
        self.name = name
        self.inputs: dict[str, InputPort] = {}
        self.outputs: dict[str, OutputPort] = {}

    def add_input(self, name: str, media: str = "application/octet-stream") -> InputPort:
        port = InputPort(name=name, media=media)
        self.inputs[name] = port
        return port

    def add_output(
        self, name: str, media: str = "application/octet-stream"
    ) -> OutputPort:
        port = OutputPort(name=name, media=media)
        self.outputs[name] = port
        return port

    def wire(self, output: OutputPort, input_port: InputPort) -> None:
        local, remote = paired_streams()
        output.subscribe(local)

        async def _pump() -> None:
            await input_port.accept(remote)

        # Caller should start _pump in nursery; provide helper:
        self._pending_wire = (output, input_port, local, remote)

    async def connect(self, output: OutputPort, input_port: InputPort) -> None:
        local, remote = paired_streams()
        output.subscribe(local)
        await input_port.accept(remote)
