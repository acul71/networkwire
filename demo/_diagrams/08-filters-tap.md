```mermaid
sequenceDiagram
  participant Tap as nwctl tap
  participant PeerA as peer-a
  participant PeerB as peer-b
  participant Http as HTTP backend
  participant Curl as curl
  PeerA->>PeerB: dial
  PeerB->>Http: backend up
  PeerA->>PeerA: TCP link splice
  Tap->>PeerA: tap filter on splice path
  Curl->>PeerA: GET local bind
  PeerA->>PeerB: bytes through splice
  Note over Tap: capture to tap file
  PeerB->>Http: HTTP
  Http-->>Curl: HTTP 200
  Note over Tap: tap_bytes greater than 0
```