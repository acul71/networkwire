```mermaid
sequenceDiagram
  participant PeerA as peer-a
  participant PeerB as peer-b
  participant ACL as port ACL
  participant Audit as audit log
  participant Curl as curl
  Note over ACL: ACL configured on expose
  Curl->>PeerA: link via unauthorized path
  ACL-->>Curl: deny HTTP not 200
  Audit->>Audit: record deny event
  PeerA->>PeerB: dial authorized peer
  PeerA->>PeerA: link allowed splice
  Curl->>PeerA: GET
  ACL-->>Curl: allow HTTP 200
  Audit->>Audit: record allow event
  PeerA->>PeerA: topology sign then verify
```