# Demo 19 — Room hub media frames (N→1)

**10 client peers** each `link` to `room-media`. A stdlib length-prefixed frame hub fan-outs opaque binary chunks to the other clients (SFU-*shaped*, not LiveKit/WebRTC).

Stand-in for audio/picture packets: payloads are short unique blobs; the demo only checks delivery.

## Sketch

```mermaid
sequenceDiagram
  participant C as clients x10
  participant H as peer-hub
  participant F as frame_hub
  H->>F: expose room-media tcp-out
  C->>H: dial + link x10
  C->>F: length-prefixed frame
  F-->>C: fan-out to other 9
```

## Drop-in later

Point `tcp-out` at a real SFU/signaling port instead of `frame_hub.py`. py-libp2p WebRTC is a peer **transport**, not this hub.

## Run

```bash
./demo/19-room-hub-media/run.sh
CLIENTS=3 ./demo/19-room-hub-media/run.sh
```

## Claim

N NetworkWire links into one media-shaped hub; application fan-out of binary frames.
