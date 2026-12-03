# 09 — UI topology (SP8)

Patchbay HTTP UI: `/` returns HTML; `/api/topology` lists the dialed peer.

## Sketch

```mermaid
sequenceDiagram
  participant Browser as browser
  participant UI as Patchbay UI
  participant PeerA as peer-a
  participant PeerB as peer-b
  Note over PeerA,PeerB: daemons start, A dials B
  PeerA->>PeerB: dial
  Browser->>UI: GET /
  UI-->>Browser: HTML 200
  Browser->>UI: GET /api/topology
  UI->>PeerA: read dialed peers
  UI-->>Browser: JSON lists peer-b
  Note over Browser: PASS html + topology API
```

Canonical source: [`demo/_diagrams/09-ui-topology.md`](../_diagrams/09-ui-topology.md).

## Run

```bash
./demo/09-ui-topology/run.sh
KEEP=1 ./demo/09-ui-topology/run.sh   # then open ui from RESULT.txt
```

## Expected output

```text
demo: 09-ui-topology
result: PASS
html_status: 200
peer_b_in_topology: True
claim: UI HTML + /api/topology lists dialed peer
```
