```mermaid
sequenceDiagram
  participant HttpSrv as http.server
  participant PeerB as peer-b
  participant P2P as libp2p
  participant PeerA as peer-a
  participant Curl as curl
  Note over PeerA,PeerB: start daemons on loopback
  PeerA->>PeerB: dial manual multiaddr
  HttpSrv->>PeerB: local backend
  PeerB->>P2P: expose echo-http
  PeerA->>PeerA: link TCP splice to local bind
  Curl->>PeerA: GET via local bind
  PeerA->>P2P: splice stream
  P2P->>PeerB: to echo-http
  PeerB->>HttpSrv: HTTP request
  HttpSrv-->>Curl: HTTP 200 through splice
  PeerA->>PeerA: unlink (optional teardown)
```