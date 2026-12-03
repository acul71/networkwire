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