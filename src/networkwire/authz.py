"""SP9 — AuthZ: trust modes, ACL/grants, audit log, topology signing."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from libp2p.crypto.ed25519 import Ed25519PublicKey
from libp2p.crypto.keys import PrivateKey, PublicKey

logger = logging.getLogger("networkwire.authz")


class TrustMode(str, Enum):
    OPEN = "open"
    ALLOWLIST = "allowlist"
    STRICT = "strict"

    @classmethod
    def parse(cls, raw: str) -> TrustMode:
        try:
            return cls(raw.strip().lower())
        except ValueError as e:
            raise ValueError(
                f"unknown trust mode '{raw}' (expected open|allowlist|strict)"
            ) from e


@dataclass
class PortACL:
    """
    Empty allow set for a port => only global allowlist applies.
    Optional per-(port, peer) expiry via grants.
    """

    _by_port: dict[str, set[str]] = field(default_factory=dict)
    # (port_id, peer_id) -> exp_unix or None (no expiry)
    _expiry: dict[tuple[str, str], float | None] = field(default_factory=dict)

    def set_peers(self, port_id: str, peers: set[str]) -> None:
        self._by_port[port_id] = set(peers)
        # drop expiries for peers no longer listed
        for key in list(self._expiry):
            if key[0] == port_id and key[1] not in peers:
                del self._expiry[key]

    def allow(self, port_id: str, peer_id: str) -> None:
        self._by_port.setdefault(port_id, set()).add(peer_id)

    def grant(
        self, port_id: str, peer_id: str, *, ttl_secs: float | None = None
    ) -> dict[str, Any]:
        """Allow peer on port; optional TTL from now."""
        self.allow(port_id, peer_id)
        exp: float | None = None
        if ttl_secs is not None and ttl_secs > 0:
            exp = time.time() + float(ttl_secs)
        self._expiry[(port_id, peer_id)] = exp
        return {
            "port_id": port_id,
            "peer_id": peer_id,
            "exp_unix": exp,
            "ttl_secs": ttl_secs,
        }

    def clear(self, port_id: str) -> None:
        self._by_port.pop(port_id, None)
        for key in list(self._expiry):
            if key[0] == port_id:
                del self._expiry[key]

    def peers_for(self, port_id: str) -> set[str] | None:
        return self._by_port.get(port_id)

    def permits(self, port_id: str, peer_id: str, global_allows: bool) -> bool:
        if not global_allows:
            return False
        specific = self._by_port.get(port_id)
        if specific is None:
            return True
        if peer_id not in specific:
            return False
        exp = self._expiry.get((port_id, peer_id))
        if exp is not None and time.time() > exp:
            return False
        return True

    def grant_expired(self, port_id: str, peer_id: str) -> bool:
        """True if peer was listed but grant TTL elapsed."""
        specific = self._by_port.get(port_id)
        if not specific or peer_id not in specific:
            return False
        exp = self._expiry.get((port_id, peer_id))
        return exp is not None and time.time() > exp

    def to_dict(self) -> dict[str, Any]:
        grants = []
        for (port_id, peer_id), exp in sorted(self._expiry.items()):
            grants.append(
                {"port_id": port_id, "peer_id": peer_id, "exp_unix": exp}
            )
        return {
            "ports": {k: sorted(v) for k, v in self._by_port.items()},
            "grants": grants,
        }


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


class TrustStore:
    """Pinned peer_id → Ed25519 public key (hex) map for strict topology verify."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self._keys: dict[str, PublicKey] = {}
        if path is not None and path.exists():
            self.load(path)

    def load(self, path: Path) -> None:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("trust store must be a JSON object")
        for peer_id, hex_key in data.items():
            raw = bytes.fromhex(str(hex_key))
            self._keys[str(peer_id)] = Ed25519PublicKey.from_bytes(raw)

    def put(self, peer_id: str, public_key: PublicKey) -> None:
        self._keys[peer_id] = public_key

    def get(self, peer_id: str) -> PublicKey | None:
        return self._keys.get(peer_id)

    def to_jsonable(self) -> dict[str, str]:
        out: dict[str, str] = {}
        for peer_id, key in self._keys.items():
            out[peer_id] = key.to_bytes().hex()
        return out

    def save(self, path: Path | None = None) -> None:
        dest = path or self.path
        if dest is None:
            raise ValueError("no trust store path")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(self.to_jsonable(), indent=2), encoding="utf-8")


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
