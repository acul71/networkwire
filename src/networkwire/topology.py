"""GossipSub topology descriptors for `/networkwire/topology/v1`."""

from __future__ import annotations

import json
import time
from typing import Any

TOPOLOGY_TOPIC = "/networkwire/topology/v1"
MAX_TOPOLOGY_BYTES = 64 * 1024


def build_descriptor(
    *,
    peer_id: str,
    node_name: str,
    listen_addrs: list[str],
    ports: list[dict[str, Any]],
    active_links: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "peer_id": peer_id,
        "node_name": node_name,
        "timestamp": int(time.time()),
        "listen_addrs": list(listen_addrs),
        "ports": list(ports),
        "active_links": list(active_links or []),
    }


def encode_descriptor(desc: dict[str, Any]) -> bytes:
    raw = json.dumps(desc, separators=(",", ":")).encode("utf-8")
    if len(raw) > MAX_TOPOLOGY_BYTES:
        raise ValueError(
            f"topology descriptor {len(raw)} bytes exceeds {MAX_TOPOLOGY_BYTES}"
        )
    return raw


def decode_descriptor(data: bytes) -> dict[str, Any]:
    if len(data) > MAX_TOPOLOGY_BYTES:
        raise ValueError("topology message too large")
    obj = json.loads(data.decode("utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("topology descriptor must be object")
    if "peer_id" not in obj or "ports" not in obj:
        raise ValueError("topology descriptor missing peer_id/ports")
    return obj
