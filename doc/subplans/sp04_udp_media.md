# SP4 — UDP / Media Drivers

**Status:** done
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

## Depth exit notes (SP4+)

- `scripts/smoke-udp.sh` does a real `udp:` round-trip (aligned with demo 05)
- DNS always-runnable: [`demo/12-dns-udp`](../../demo/12-dns-udp/)
- FFmpeg when present (else `ALLOW_SKIP=1`): [`demo/13-rtp-ffmpeg`](../../demo/13-rtp-ffmpeg/)
- Semantics: [udp_semantics.md](../udp_semantics.md)
