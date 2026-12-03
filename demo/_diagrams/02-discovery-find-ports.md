```mermaid
sequenceDiagram
  participant Http as http.server
  participant PeerB as peer-b
  participant Gossip as GossipSub
  participant PeerA as peer-a
  participant Curl as curl
  Note over PeerA,PeerB: start daemons
  PeerA->>PeerB: dial
  Http->>PeerB: llama-api backend
  PeerB->>Gossip: advertise ports
  PeerA->>Gossip: find-ports
  Gossip-->>PeerA: sees remote llama-api
  PeerA->>PeerA: link llama-api splice
  Curl->>PeerA: GET local bind
  PeerA->>PeerB: TCP through splice
  PeerB->>Http: forward
  Http-->>Curl: HTTP 200
```