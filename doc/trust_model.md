# NetworkWire trust model (SP9+)

Private mesh ≠ confidential compute. NetworkWire moves bytes between peers you choose to trust; it does not provide end-to-end application confidentiality by itself.

## Trust modes (`--trust-mode`)

| Mode | Behavior |
|---|---|
| `open` | Dev default. Empty allowlist = allow all peers. Topology signatures optional. |
| `allowlist` | Use `--allowlist peer1,peer2,…`. Unknown peers skipped for topology/data. |
| `strict` | Allowlist semantics **plus** GossipSub topology must verify against `--trust-store` (peer_id → Ed25519 pubkey hex). Unsigned or forged ads are audited as `deny_topology` and dropped. |

Daemon prints `pubkey=…` at start so operators can pin peers into a shared trust-store JSON.

## Port ACL and grants

- `nwctl acl-set <port> --peer <id>` — replace allow set for a port.
- `nwctl grant <port> --peer <id> [--ttl SECONDS]` — allow with optional expiry (`grant_expired` / `deny_link` when TTL elapses).

Empty port ACL still means “any allowlisted (or open-mesh) peer may dial that port.”

## Honesty

Encryption of the libp2p transport protects the pipe, not the apps at either end. Treat exposed `tcp-out` / `udp-out` / `tun-out` like binding a service on a LAN you only half control.
