# Demo 13 — FFmpeg / UDP media (SP4+)

Short AAC sine tone packaged as MPEG-TS over UDP, patched PC_1 → PC_2 null sink through NetworkWire’s length-prefixed UDP splice.

## Dependencies

- `ffmpeg` on `PATH`. If missing: `ALLOW_SKIP=1` (default) → `SKIP`; set `ALLOW_SKIP=0` to fail hard.

## Sketch

```mermaid
sequenceDiagram
  participant FF as ffmpeg (PC_1)
  participant A as peer-a
  participant B as peer-b
  participant S as UDP null sink
  B->>S: udp-out expose
  A->>B: dial + link udp:
  FF->>A: MPEG-TS/UDP 1s sine
  A->>B: framed datagrams
  B->>S: packet count ≥ 1
```

## Run

```bash
./demo/13-rtp-ffmpeg/run.sh
ALLOW_SKIP=0 ./demo/13-rtp-ffmpeg/run.sh   # require ffmpeg
```

## Honesty

This proves bytes cross the splice — not transparent LAN RTP latency/jitter. See [`doc/udp_semantics.md`](../../doc/udp_semantics.md).
