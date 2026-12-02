"""SP9 — AuthZ: per-port ACL, audit log, topology signing."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from libp2p.crypto.keys import PrivateKey, PublicKey

logger = logging.getLogger("networkwire.authz")


@dataclass
class PortACL:
    """Empty allow set for a port => only global allowlist applies."""

    _by_port: dict[str, set[str]] = field(default_factory=dict)

    def set_peers(self, port_id: str, peers: set[str]) -> None:
        self._by_port[port_id] = set(peers)

    def allow(self, port_id: str, peer_id: str) -> None:
        self._by_port.setdefault(port_id, set()).add(peer_id)

    def clear(self, port_id: str) -> None:
        self._by_port.pop(port_id, None)

    def peers_for(self, port_id: str) -> set[str] | None:
        return self._by_port.get(port_id)

    def permits(self, port_id: str, peer_id: str, global_allows: bool) -> bool:
        if not global_allows:
            return False
        specific = self._by_port.get(port_id)
        if specific is None:
            return True
        return peer_id in specific

    def to_dict(self) -> dict[str, list[str]]:
        return {k: sorted(v) for k, v in self._by_port.items()}


class AuditLog:
    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self._mem: list[dict[str, Any]] = []

    def record(self, action: str, **fields: Any) -> None:
        entry = {"ts": time.time(), "action": action, **fields}
        self._mem.append(entry)
        if len(self._mem) > 5000:
            self._mem = self._mem[-2500:]
        if self.path is not None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, separators=(",", ":")) + "\n")
        logger.info("audit %s %s", action, fields)

    def recent(self, n: int = 50) -> list[dict[str, Any]]:
        return list(self._mem[-n:])


def _canonical(desc: dict[str, Any]) -> bytes:
    body = {k: v for k, v in desc.items() if k != "signature"}
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")


def sign_descriptor(desc: dict[str, Any], private_key: PrivateKey) -> dict[str, Any]:
    digest = hashlib.sha256(_canonical(desc)).digest()
    sig = private_key.sign(digest)
    out = dict(desc)
    out["signature"] = sig.hex()
    return out


def verify_descriptor(desc: dict[str, Any], public_key: PublicKey) -> bool:
    sig_hex = desc.get("signature")
    if not isinstance(sig_hex, str) or not sig_hex:
        return False
    try:
        sig = bytes.fromhex(sig_hex)
        digest = hashlib.sha256(_canonical(desc)).digest()
        return bool(public_key.verify(digest, sig))
    except Exception:  # noqa: BLE001
        return False
