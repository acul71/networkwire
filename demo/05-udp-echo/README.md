# 05 — UDP echo (SP4)

Datagram round-trip through `udp-out` (length-prefixed over libp2p). Uses `nwctl link … --local udp:127.0.0.1:0`.

## Sketch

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

Canonical source: [`demo/_diagrams/05-udp-echo.md`](../_diagrams/05-udp-echo.md).

## Run

```bash
./demo/05-udp-echo/run.sh
```

## Expected output

```text
demo: 05-udp-echo
result: PASS
payload: nw-udp-demo-…
echoed: nw-udp-demo-…   # same string
claim: UDP datagram round-trips through udp-out length-prefixed splice
```

Must-see: `local_scheme=udp` on the link JSON; echoed payload equals sent payload.
