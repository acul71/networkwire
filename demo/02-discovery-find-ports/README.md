# 02 — Discovery / find-ports (SP2)

After dial, GossipSub topology advertises ports; `find-ports` sees the remote name, then a TCP link returns HTTP 200.

## Sketch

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

Canonical source: [`demo/_diagrams/02-discovery-find-ports.md`](../_diagrams/02-discovery-find-ports.md).

## Run

```bash
./demo/02-discovery-find-ports/run.sh
KEEP=1 ./demo/02-discovery-find-ports/run.sh
```

## Expected output

IDs/ports change each run. Healthy `RESULT.txt`:

```text
demo: 02-discovery-find-ports
result: PASS
http_status: 200
claim: find-ports sees remote llama-api after dial; HTTP 200 through link
```

Must-see: `find-ports` JSON contains `llama-api`, then `http_status=200`.
