# UDP semantics on NetworkWire

NetworkWire’s `udp:` local bind and `udp-out` / `udp-in` drivers carry datagrams as **length-prefixed payloads over reliable libp2p streams**, not as raw LAN UDP end-to-end.

## What you get

- Local apps still speak ordinary UDP to the bind address returned by `nwctl link … --local udp:127.0.0.1:0`.
- Each datagram is framed and sent on a stream; the far side re-emits a UDP datagram toward the exposed target.
- Ordering and delivery follow the stream (TCP/QUIC stream semantics underneath), so **loss and reorder of the wire path are hidden** unless the stream fails.

## What you do not get

- Transparent LAN UDP (no automatic preservation of IP TTL, DF bit, or true datagram drop).
- Guaranteed low latency or bounded jitter suitable for production RTP without measurement.
- Multi-gigabit TUN/VPN performance claims.

## Demos

| Demo | Proof |
|---|---|
| [`05-udp-echo`](../demo/05-udp-echo/) | Echo bytes round-trip |
| [`12-dns-udp`](../demo/12-dns-udp/) | DNS A query through the splice |
| [`13-rtp-ffmpeg`](../demo/13-rtp-ffmpeg/) | FFmpeg MPEG-TS/UDP when `ffmpeg` is installed |

## Operator note

Prefer TCP drivers for request/response HTTP-style services. Use UDP drivers when the **application protocol** is datagram-shaped (DNS, RTP, games) and you accept stream-backed delivery.
