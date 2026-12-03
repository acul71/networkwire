"""SP7 — Inline stream filters (tap / throttle / chaos)."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import trio

logger = logging.getLogger("networkwire.filters")


class ByteFilter(Protocol):
    async def process(self, data: bytes) -> bytes | None:
        """Return bytes to forward, or None to drop."""


@dataclass
class TapFilter:
    path: Path
    _fh: Any = field(default=None, repr=False)

    def __post_init__(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.path.open("ab")

    async def process(self, data: bytes) -> bytes | None:
        if self._fh:
            self._fh.write(data)
            self._fh.flush()
        return data

    def close(self) -> None:
        if self._fh:
            self._fh.close()
            self._fh = None


@dataclass
class ThrottleFilter:
    bytes_per_sec: float
    _budget: float = 0.0
    _last: float = field(default_factory=time.monotonic)

    async def process(self, data: bytes) -> bytes | None:
        now = time.monotonic()
        elapsed = now - self._last
        self._last = now
        self._budget = min(
            self.bytes_per_sec * 2, self._budget + elapsed * self.bytes_per_sec
        )
        while self._budget < len(data):
            need = (len(data) - self._budget) / max(self.bytes_per_sec, 1.0)
            await trio.sleep(min(need, 0.05))
            now = time.monotonic()
            elapsed = now - self._last
            self._last = now
            self._budget += elapsed * self.bytes_per_sec
        self._budget -= len(data)
        return data


@dataclass
class ChaosFilter:
    drop_rate: float = 0.0
    delay_ms: float = 0.0

    async def process(self, data: bytes) -> bytes | None:
        if self.drop_rate > 0:
            if ((time.time_ns() // 1000) + len(data)) % 1000 < int(
                self.drop_rate * 1000
            ):
                return None
        if self.delay_ms > 0:
            await trio.sleep(self.delay_ms / 1000.0)
        return data


@dataclass
class MaxBytesFilter:
    """Hard transfer cap — stop forwarding after `limit` bytes (SP7+ guardrail)."""

    limit: int
    _seen: int = 0
    exhausted: bool = False
    _on_trip: Any = field(default=None, repr=False)

    async def process(self, data: bytes) -> bytes | None:
        if self.exhausted:
            return None
        if self._seen >= self.limit:
            self._trip()
            return None
        remain = self.limit - self._seen
        if len(data) > remain:
            self._seen = self.limit
            self._trip()
            return data[:remain] if remain > 0 else None
        self._seen += len(data)
        if self._seen >= self.limit:
            self._trip()
        return data

    def _trip(self) -> None:
        if self.exhausted:
            return
        self.exhausted = True
        if callable(self._on_trip):
            try:
                self._on_trip()
            except Exception:  # noqa: BLE001
                logger.warning("max-bytes on_trip callback failed", exc_info=True)


@dataclass
class FilterChain:
    filters: list[Any] = field(default_factory=list)

    @property
    def exhausted(self) -> bool:
        return any(getattr(f, "exhausted", False) for f in self.filters)

    async def process(self, data: bytes) -> bytes | None:
        cur: bytes | None = data
        for f in self.filters:
            if cur is None:
                return None
            cur = await f.process(cur)
        return cur

    def close(self) -> None:
        for f in self.filters:
            close = getattr(f, "close", None)
            if callable(close):
                close()


def build_filter(
    kind: str,
    *,
    path: str | None = None,
    bytes_per_sec: float = 0,
    drop_rate: float = 0,
    delay_ms: float = 0,
    max_bytes: int = 0,
    on_trip: Any | None = None,
) -> Any:
    if kind == "tap":
        if not path:
            raise ValueError("tap filter requires path")
        return TapFilter(Path(path))
    if kind == "throttle":
        if bytes_per_sec <= 0:
            raise ValueError("throttle requires bytes_per_sec > 0")
        return ThrottleFilter(bytes_per_sec=bytes_per_sec)
    if kind == "chaos":
        return ChaosFilter(drop_rate=drop_rate, delay_ms=delay_ms)
    if kind in ("max-bytes", "max_bytes"):
        if max_bytes <= 0:
            raise ValueError("max-bytes requires max_bytes > 0")
        return MaxBytesFilter(limit=int(max_bytes), _on_trip=on_trip)
    raise ValueError(f"unknown filter type: {kind}")
