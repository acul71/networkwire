"""PeerID allowlist (empty = allow all; for local/dev only)."""

from __future__ import annotations


class Allowlist:
    def __init__(self, peers: set[str] | None = None) -> None:
        self._peers = set(peers or ())

    @property
    def open_mode(self) -> bool:
        return not self._peers

    def allows(self, peer_id: str) -> bool:
        return self.open_mode or peer_id in self._peers

    def add(self, peer_id: str) -> None:
        self._peers.add(peer_id)

    def remove(self, peer_id: str) -> None:
        self._peers.discard(peer_id)

    def as_list(self) -> list[str]:
        return sorted(self._peers)
