# SP9 — AuthZ Hardening

**Status:** done
**Depends on:** SP1

## Problem

PeerID identity ≠ authorization. Untrusted meshes must not allow arbitrary `LINK` to Postgres or exposed ports.

## Adds

### Minimum (with SP1)

- PeerID allowlist for data/control
- Empty allowlist = dev-only; warn loudly

### Full

- Signed port descriptors on GossipSub ads
- Per-port capability grants / ACLs
- Audit log of expose/link/unlink
- Optional mutual policy (“only these peers may dial `pg-staging`”)

## Entry criteria

- SP1 protocols defined

## Exit criteria

- Untrusted peer cannot link or consume exposed ports without grant
- Documented trust model (private mesh ≠ confidential compute — same honesty as peer-lm)

## Depth exit notes (SP9+)

- `--trust-mode open|allowlist|strict` + optional `--trust-store` (peer_id → Ed25519 pubkey hex)
- `strict` verifies GossipSub topology signatures on receive; forged/unsigned ads → `deny_topology`
- `nwctl grant <port> --peer <id> [--ttl SECONDS]`; expired grants → `grant_expired` / `deny_link`
- Trust model: [trust_model.md](../trust_model.md) · security tests in `tests/test_security.py`
