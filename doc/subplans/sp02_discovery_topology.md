# SP2 — Discovery & Topology

**Status:** done  
**Depends on:** SP1  
**Informed by:** peer-lm `auto` ladder; universal-connectivity GossipSub/bootstrap

## Problem

Agents should find ports by peer name/tags without pasting multiaddrs; WAN peers need relay/DCUtR.

## Delivered

- GossipSub topic `/networkwire/topology/v1` with size-bounded JSON node descriptors (`peer_id` must match gossip `from_id`)
- `nwctl find-ports` / richer `nwctl peers` (includes advertised ports)
- Connect modes `manual | lan | relay | auto` — see [connect_modes.md](../connect_modes.md)
- Circuit Relay v2 client + hop (`networkwired --role relay`); dial via `CircuitV2Transport.dial` (not `host.connect`, which strips circuit addrs)
- Flags: `--relay`, `--reserve-relay`, `--dial-via-relay`, `--no-dcutr`
- Smokes: `scripts/smoke-discovery.sh`, `scripts/smoke-relay-local.sh`

## Exit criteria

- [x] Discover `llama-api` by name via GossipSub after dial (`smoke-discovery`)
- [x] Local 3-process WAN-style path via relay (`smoke-relay-local`)
- [x] Documented connect-mode behavior

## Non-goals (still deferred)

- Perfect public DHT-only discovery
- Depending solely on `bootstrap.libp2p.io` for private meshes
- Cryptographic signature on descriptors beyond `from_id` match (SP9)
