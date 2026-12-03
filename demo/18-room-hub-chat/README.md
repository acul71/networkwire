# Demo 18 — Room hub chat (N→1)

**10 client peers** (override with `CLIENTS=`) each `link` to one hub port `room-chat`. A stdlib TCP chat process on the hub fan-outs lines to everyone else.

## Sketch

```mermaid
sequenceDiagram
  participant C as clients x10
  participant H as peer-hub
  participant R as room_server
  H->>R: expose room-chat tcp-out
  C->>H: dial + link x10
  C->>R: cN: hello-from-N
  R-->>C: broadcast to other 9
```

## Run

```bash
./demo/18-room-hub-chat/run.sh
CLIENTS=3 ./demo/18-room-hub-chat/run.sh   # faster local check
```

## Claim

N NetworkWire unicast links into one exposed chat hub; application fan-out (not full-mesh).
