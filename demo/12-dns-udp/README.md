# Demo 12 — DNS over UDP splice (SP4+)

PC_2 runs a tiny stdlib DNS responder behind `udp-out`. PC_1 binds `udp:` and queries `demo.networkwire.local` → `127.0.0.1`.

## Sketch

```mermaid
sequenceDiagram
  participant C as PC_1 client
  participant A as peer-a
  participant B as peer-b
  participant D as dns_responder
  B->>D: udp-out expose
  A->>B: dial + link udp:
  C->>A: DNS A query
  A->>B: length-prefixed frames
  B->>D: UDP datagram
  D-->>C: A 127.0.0.1
```

## Run

```bash
./demo/12-dns-udp/run.sh
```

## Semantics

Reliable-stream framing ≠ raw UDP loss/reorder. See [`doc/udp_semantics.md`](../../doc/udp_semantics.md).
