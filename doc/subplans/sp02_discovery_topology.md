# SP2 — Discovery & Topology

**Status:** todo  
**Depends on:** SP1  
**Informed by:** peer-lm `auto` ladder; universal-connectivity GossipSub/bootstrap

## Problem

Agents should find ports by peer name/tags without pasting multiaddrs; WAN peers need relay/DCUtR.

## Adds

- GossipSub topic `/networkwire/topology/v1` with size-bounded signed node descriptors
- Richer `nwctl peers` / port search
- Optional Kademlia + private bootstrap
- Circuit Relay v2 + DCUtR; connect modes `lan | relay | auto` (peer-lm pattern)

## Entry criteria

- SP1 LAN splice demo works
- Allowlist in place

## Exit criteria

- Discover `llama-api` by name/tag on LAN via GossipSub or mDNS ads
- At least one WAN path via relay (local 3-process smoke acceptable)
- Documented connect-mode behavior

## Non-goals

- Perfect public DHT-only discovery
- Depending solely on `bootstrap.libp2p.io` for private meshes
