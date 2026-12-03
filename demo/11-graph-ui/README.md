# Demo 11 — Graph UI (SP8+)

SVG drag-link patchbay with live WebSocket topology.

## Sketch

```mermaid
sequenceDiagram
  participant BR as Browser
  participant A as peer-a (--ui-port)
  participant B as peer-b
  B->>B: expose echo-http
  A->>B: dial
  BR->>A: GET / + /static/patchbay.*
  BR->>A: GET /ws/topology
  A-->>BR: topology JSON (peer-b listed)
  Note over BR: drag OUT → local bind = POST /api/link
```

## Run

```bash
./demo/11-graph-ui/run.sh
KEEP=1 ./demo/11-graph-ui/run.sh   # leave UI up for manual drag-link
```

## Claim

HTTP serves patchbay HTML/CSS/JS; `/api/topology` and `/ws/topology` both list the dialed peer. Drag-link uses the same semantics as `nwctl link`.
