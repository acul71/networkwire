"""SP6 — Asyncio bridge: run Trio WireNode APIs from asyncio apps."""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Callable

logger = logging.getLogger("networkwire.asyncio_bridge")


class AsyncioWireNode:
    """
    Thin bridge: schedule Trio coroutines onto a background trio loop thread.

    Full daemon embedding still prefers Trio. This helper is for calling
    selected async helpers (e.g. sdk.EmbeddableNode) from asyncio.
    """

    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None

    async def run_trio(self, afn: Callable[..., Any], *args: Any, **kwargs: Any) -> Any:
        """Run a Trio async function to completion from asyncio."""
        import trio

        return await asyncio.to_thread(trio.run, afn, *args)

    async def open_memory_ports(self, name: str = "asyncio-bridge"):
        from networkwire.sdk import EmbeddableNode

        node = EmbeddableNode(name=name)
        return node
