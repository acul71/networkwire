"""Unit tests for length-prefixed JSON frames."""

from __future__ import annotations

import pytest

from networkwire.framing import read_json_frame, write_json_frame


class BufStream:
    def __init__(self) -> None:
        self.store = bytearray()

    async def write(self, data: bytes) -> None:
        self.store.extend(data)

    async def read(self, n: int | None = None) -> bytes:
        assert n is not None
        if len(self.store) < n:
            raise AssertionError("not enough data")
        out = bytes(self.store[:n])
        del self.store[:n]
        return out


@pytest.mark.trio
async def test_json_frame_roundtrip() -> None:
    s = BufStream()
    await write_json_frame(s, {"ok": True, "n": 1})
    obj = await read_json_frame(s)
    assert obj == {"ok": True, "n": 1}
