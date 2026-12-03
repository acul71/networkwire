"""Security harness: malformed / oversized peer & IPC inputs."""

from __future__ import annotations

import json
import struct
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from libp2p.crypto.ed25519 import create_new_key_pair

from networkwire.allowlist import Allowlist
from networkwire.authz import (
    PortACL,
    TrustMode,
    TrustStore,
    sign_descriptor,
    verify_descriptor,
)
from networkwire.framing import _MAX_FRAME, read_json_frame, write_json_frame
from networkwire.ipc import _read_line, handle_request
from networkwire.node import NodeConfig, WireNode
from networkwire.scenes import Scene, SceneStore
from networkwire.topology import (
    MAX_TOPOLOGY_BYTES,
    decode_descriptor,
    encode_descriptor,
)
from networkwire.ui import server as ui_server


class BufStream:
    """In-memory libp2p-like stream for framing tests."""

    def __init__(self, initial: bytes = b"") -> None:
        self.store = bytearray(initial)

    async def write(self, data: bytes) -> None:
        self.store.extend(data)

    async def read(self, n: int | None = None) -> bytes:
        assert n is not None
        if not self.store:
            return b""
        out = bytes(self.store[:n])
        del self.store[:n]
        return out


class LineStream:
    """Trio-like stream for IPC line reader tests."""

    def __init__(self, data: bytes) -> None:
        self._data = data
        self._pos = 0

    async def receive_some(self, max_bytes: int) -> bytes:
        if self._pos >= len(self._data):
            return b""
        chunk = self._data[self._pos : self._pos + max_bytes]
        self._pos += len(chunk)
        return chunk


# --- Framing / handshake (malicious peer on DATA_PROTOCOL) ---


@pytest.mark.trio
async def test_frame_rejects_oversized_length_header() -> None:
    """Claimed length > _MAX_FRAME must fail before allocating the body."""
    evil = struct.pack(">I", _MAX_FRAME + 1)
    with pytest.raises(ValueError, match="exceeds limit"):
        await read_json_frame(BufStream(evil))


@pytest.mark.trio
async def test_frame_rejects_oversized_write() -> None:
    huge = {"blob": "x" * (_MAX_FRAME + 10)}
    with pytest.raises(ValueError, match="too large"):
        await write_json_frame(BufStream(), huge)


@pytest.mark.trio
async def test_frame_rejects_non_object_json() -> None:
    payload = b"[1,2,3]"
    raw = struct.pack(">I", len(payload)) + payload
    with pytest.raises(ValueError, match="JSON object"):
        await read_json_frame(BufStream(raw))


@pytest.mark.trio
async def test_frame_rejects_invalid_utf8_payload() -> None:
    payload = b"\xff\xfe not json"
    raw = struct.pack(">I", len(payload)) + payload
    with pytest.raises(UnicodeDecodeError):
        await read_json_frame(BufStream(raw))


@pytest.mark.trio
async def test_frame_rejects_truncated_body() -> None:
    raw = struct.pack(">I", 100) + b"short"
    with pytest.raises(EOFError):
        await read_json_frame(BufStream(raw))


@pytest.mark.trio
async def test_frame_rejects_malformed_json() -> None:
    payload = b"{not-json"
    raw = struct.pack(">I", len(payload)) + payload
    with pytest.raises(json.JSONDecodeError):
        await read_json_frame(BufStream(raw))


@pytest.mark.trio
async def test_frame_accepts_max_sized_object() -> None:
    """Boundary: payload exactly at limit still parses."""
    # overhead of {"k":""} is small; fill to just under limit
    filler = "a" * (_MAX_FRAME - 8)
    obj = {"k": filler}
    payload = json.dumps(obj, separators=(",", ":")).encode()
    assert len(payload) <= _MAX_FRAME
    s = BufStream()
    await write_json_frame(s, obj)
    got = await read_json_frame(s)
    assert got["k"] == filler


# --- Topology GossipSub descriptor ---


def test_topology_rejects_oversized_decode() -> None:
    with pytest.raises(ValueError, match="too large"):
        decode_descriptor(b"x" * (MAX_TOPOLOGY_BYTES + 1))


def test_topology_rejects_oversized_encode() -> None:
    desc = {
        "peer_id": "p",
        "ports": [{"port_id": "a", "blob": "y" * (MAX_TOPOLOGY_BYTES)}],
    }
    with pytest.raises(ValueError, match="exceeds"):
        encode_descriptor(desc)


def test_topology_rejects_non_object_and_missing_fields() -> None:
    with pytest.raises(ValueError, match="object"):
        decode_descriptor(b"[1]")
    with pytest.raises(ValueError, match="missing"):
        decode_descriptor(b'{"peer_id":"x"}')
    with pytest.raises(json.JSONDecodeError):
        decode_descriptor(b"{")


def test_topology_rejects_invalid_utf8() -> None:
    with pytest.raises(UnicodeDecodeError):
        decode_descriptor(b"\xff\xfe")


# --- Local IPC (malicious/broken nwctl-shaped clients) ---


@pytest.mark.trio
async def test_ipc_line_too_long() -> None:
    stream = LineStream(b"a" * 1_000_001 + b"\n")
    with pytest.raises(ValueError, match="too long"):
        await _read_line(stream)


@pytest.mark.trio
async def test_ipc_handle_rejects_bad_params_and_methods() -> None:
    node = MagicMock()
    bad_params = await handle_request(
        node, {"id": 1, "method": "info", "params": ["not", "object"]}
    )
    assert bad_params["ok"] is False
    assert "params" in bad_params["error"]

    unknown = await handle_request(node, {"id": 2, "method": "drop_table", "params": {}})
    assert unknown["ok"] is False
    assert "unknown method" in unknown["error"]

    bad_link = await handle_request(
        node, {"id": 3, "method": "link", "params": {"target": "no-colon"}}
    )
    assert bad_link["ok"] is False
    assert "peer_id:port_id" in bad_link["error"]


@pytest.mark.trio
async def test_ipc_info_ok_on_mock() -> None:
    node = MagicMock()
    node.info.return_value = {"peer_id": "x"}
    resp = await handle_request(node, {"id": 1, "method": "info", "params": {}})
    assert resp == {"id": 1, "ok": True, "result": {"peer_id": "x"}}


# --- AuthZ / allowlist / signatures ---


def test_allowlist_closed_denies_strangers() -> None:
    al = Allowlist({"friend"})
    assert al.open_mode is False
    assert al.allows("friend")
    assert not al.allows("attacker")


def test_port_acl_denies_unlisted_when_set() -> None:
    acl = PortACL()
    acl.set_peers("secret", {"allowed-peer"})
    assert acl.permits("secret", "allowed-peer", True)
    assert not acl.permits("secret", "malicious-peer", True)
    assert not acl.permits("secret", "allowed-peer", False)  # global deny wins


def test_signature_rejects_missing_garbage_and_wrong_key() -> None:
    kp = create_new_key_pair()
    other = create_new_key_pair()
    desc = {"peer_id": "x", "ports": [], "node_name": "n", "timestamp": 1}
    signed = sign_descriptor(desc, kp.private_key)

    assert not verify_descriptor(desc, kp.public_key)  # no signature field
    bad = dict(signed)
    bad["signature"] = "not-hex!!"
    assert not verify_descriptor(bad, kp.public_key)
    bad2 = dict(signed)
    bad2["signature"] = "ab"  # too short / invalid for verify
    assert not verify_descriptor(bad2, kp.public_key)
    assert not verify_descriptor(signed, other.public_key)
    assert verify_descriptor(signed, kp.public_key)


# --- Scene path sanitization (path traversal) ---


def test_scene_name_cannot_escape_store(tmp_path) -> None:
    store = SceneStore(tmp_path)
    evil = "../../etc/passwd"
    store.save(Scene(name=evil, exposes=[{"port_id": "x", "target": "127.0.0.1:1"}]))
    files = list(tmp_path.glob("*.json"))
    assert len(files) == 1
    assert ".." not in files[0].name
    assert files[0].parent.resolve() == tmp_path.resolve()
    loaded = store.load(evil)
    assert loaded.exposes[0]["port_id"] == "x"


# --- UI HTTP request body limits ---


@pytest.mark.trio
async def test_ui_rejects_huge_content_length() -> None:
    class FakeHTTP:
        def __init__(self) -> None:
            head = (
                b"POST /api/link HTTP/1.1\r\n"
                b"Content-Length: 999999999\r\n"
                b"\r\n"
            )
            self._data = head
            self._pos = 0

        async def receive_some(self, n: int) -> bytes:
            if self._pos >= len(self._data):
                return b""
            chunk = self._data[self._pos : self._pos + n]
            self._pos += len(chunk)
            return chunk

    with pytest.raises(ValueError, match="Content-Length"):
        await ui_server._read_http_request(FakeHTTP())  # type: ignore[arg-type]


@pytest.mark.trio
async def test_ui_rejects_negative_content_length() -> None:
    class FakeHTTP:
        def __init__(self) -> None:
            self._data = (
                b"POST /api/link HTTP/1.1\r\nContent-Length: -1\r\n\r\n"
            )
            self._pos = 0

        async def receive_some(self, n: int) -> bytes:
            if self._pos >= len(self._data):
                return b""
            chunk = self._data[self._pos : self._pos + n]
            self._pos += len(chunk)
            return chunk

    with pytest.raises(ValueError, match="Content-Length"):
        await ui_server._read_http_request(FakeHTTP())  # type: ignore[arg-type]


# --- SP9+ grants / strict topology ---


def test_grant_ttl_expires(monkeypatch) -> None:
    acl = PortACL()
    acl.grant("secret", "peer-a", ttl_secs=10)
    assert acl.permits("secret", "peer-a", True)
    import networkwire.authz as authz_mod

    real_time = authz_mod.time.time
    monkeypatch.setattr(authz_mod.time, "time", lambda: real_time() + 20)
    assert not acl.permits("secret", "peer-a", True)
    assert acl.grant_expired("secret", "peer-a")


def test_strict_topology_rejects_forged(tmp_path: Path) -> None:
    good = create_new_key_pair()
    evil = create_new_key_pair()
    store_path = tmp_path / "trust.json"
    ts = TrustStore()
    ts.put("peer-good", good.public_key)
    ts.save(store_path)

    cfg = NodeConfig(
        trust_mode=TrustMode.STRICT,
        trust_store_path=store_path,
        allowlist={"peer-good", "peer-evil"},
    )
    node = WireNode(cfg)
    desc = {"peer_id": "peer-good", "ports": [], "node_name": "n", "timestamp": 1}
    signed = sign_descriptor(desc, good.private_key)
    assert node._verify_topology_desc("peer-good", signed)

    forged = sign_descriptor(desc, evil.private_key)
    assert not node._verify_topology_desc("peer-good", forged)
    unsigned = dict(desc)
    assert not node._verify_topology_desc("peer-good", unsigned)
    assert not node._verify_topology_desc("peer-unknown", signed)


def test_open_mode_skips_signature_requirement() -> None:
    cfg = NodeConfig(trust_mode=TrustMode.OPEN)
    node = WireNode(cfg)
    assert node._verify_topology_desc("anyone", {"peer_id": "anyone", "ports": []})


def test_trust_store_roundtrip(tmp_path: Path) -> None:
    kp = create_new_key_pair()
    path = tmp_path / "t.json"
    ts = TrustStore()
    ts.put("p1", kp.public_key)
    ts.save(path)
    loaded = TrustStore(path)
    assert verify_descriptor(
        sign_descriptor(
            {"peer_id": "p1", "ports": [], "node_name": "n", "timestamp": 1},
            kp.private_key,
        ),
        loaded.get("p1"),  # type: ignore[arg-type]
    )
