# SP9 — AuthZ Hardening

**Status:** todo (minimum overlaps SP1)  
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
