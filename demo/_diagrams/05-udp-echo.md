```mermaid
sequenceDiagram
  participant UdpClient as UDP client
  participant PeerA as peer-a
  participant P2P as libp2p
  participant PeerB as peer-b
  participant Echo as echo service
  PeerA->>PeerB: dial
  PeerB->>Echo: udp-out expose
  UdpClient->>PeerA: send datagram via udp link
  PeerA->>P2P: libp2p datagram
  P2P->>PeerB: deliver
  PeerB->>Echo: UDP payload
  Echo-->>PeerB: echo same payload
  PeerB->>P2P: return datagram
  P2P->>PeerA: to udp link
  PeerA-->>UdpClient: echoed payload
```