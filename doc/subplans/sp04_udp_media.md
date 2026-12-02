# SP4 — UDP / Media Drivers

**Status:** deferred  
**Depends on:** SP1, SP2

## Problem

Datagram apps (DNS, RTP/FFmpeg, MAVLink, LAN games) need local UDP ports patched across peers.

## Adds

- `udp-in` / `udp-out` with length-prefixed framing over reliable libp2p streams
- Evaluate QUIC datagrams only if py-libp2p exposes a usable app API

## Entry criteria

- Explicit user demand; SP1 TCP path solid

## Exit criteria

- One real UDP demo (DNS or FFmpeg) with documented semantics vs raw UDP (latency, loss, reordering)

## Caution

Reliable streams change UDP loss/latency behavior; do not over-promise “transparent UDP.”
