# 01 — Two-peer link (explicit dial)

Shows how the HTML control panel gets a remote peer: **not auto-wire**. You start peer B, **dial** from A, **expose** a service on B, then **link**. Traffic is proven with `curl` through the local splice endpoint.

## Sketch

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

Canonical source: [`demo/_diagrams/01-two-peer-link.md`](../_diagrams/01-two-peer-link.md).

## What it proves

1. Two `networkwired` processes start on loopback.
2. A dials B’s listen multiaddr (`connect-mode manual`, no mDNS — deterministic on loopback).
3. B exposes `echo-http` → local `http.server`.
4. A links `peer-b:echo-http` → local TCP bind.
5. `curl` to that bind returns **HTTP 200** (directory listing).
6. Optional: open A’s patchbay UI and see the peer / create another link by hand.

## Run

```bash
# from repo root
uv sync
./demo/01-two-peer-link/run.sh
```

Artifacts land in `logs/<UTC-timestamp>/` (see `RESULT.txt`).

Keep processes alive for the browser UI (ports are chosen free; see `RESULT.txt`):

```bash
KEEP=1 ./demo/01-two-peer-link/run.sh
# open ui_a / ui_b from RESULT.txt, then Ctrl-C when done
```

## Manual equivalent

```bash
# Terminal B
networkwired --ipc /tmp/nw-b.sock --listen /ip4/127.0.0.1/tcp/0 \
  --node-name peer-b --connect-mode manual --no-mdns --ui-port 8788
nwctl --ipc /tmp/nw-b.sock info --json   # copy listen_addrs[0]
python -m http.server 18765 --bind 127.0.0.1 &
nwctl --ipc /tmp/nw-b.sock expose --name echo-http --driver tcp-out \
  --target 127.0.0.1:18765 --json

# Terminal A
networkwired --ipc /tmp/nw-a.sock --listen /ip4/127.0.0.1/tcp/0 \
  --node-name peer-a --connect-mode manual --no-mdns --ui-port 8787
nwctl --ipc /tmp/nw-a.sock dial '<ADDR_B>' --json
nwctl --ipc /tmp/nw-a.sock link '<PEER_B>:echo-http' --local tcp:127.0.0.1:0 --json
```

## Expected output

Peer IDs and ports change every run. A healthy run looks like this (from `logs/20261203-001659/`):

**Console (trimmed)**

```text
=== demo/01-two-peer-link  20261203-001659 ===
http_backend=127.0.0.1:59177
peer-a=12D3KooWFxtSAKk…  ui=http://127.0.0.1:43851/
peer-b=12D3KooWPsaoA1Du…  ui=http://127.0.0.1:53007/
addr-b=/ip4/127.0.0.1/tcp/33765/p2p/12D3KooWPsaoA1Du…

expose: { "port_id": "echo-http", "driver": "tcp-out", … }
dial:   { "status": "connected", … }
peers-a: { "peers": [ { "node_name": "peer-b", "connected": true, … } ] }
link:   { "remote_port": "echo-http", "status": "listening",
          "local_endpoint": "127.0.0.1:34593", … }
curl http://127.0.0.1:34593/
http_status=200
OK — proof in …/logs/20261203-001659
```

**`RESULT.txt`**

```text
demo: 01-two-peer-link
stamp: 20261203-001659
result: PASS
http_status: 200
peer_a: 12D3KooWFxtSAKkRA3rqe7JC5BoBYADKBfj6Mk2mbDBKzF2oMzsi
peer_b: 12D3KooWPsaoA1DuNV8eWY89nnZ7TqedeTQmLgj9KW9qJ9qejyFq
addr_b: /ip4/127.0.0.1/tcp/33765/p2p/12D3KooWPsaoA1DuNV8eWY89nnZ7TqedeTQmLgj9KW9qJ9qejyFq
local_endpoint: 127.0.0.1:34593
link_id: lnk-e9ce9420
ui_a: http://127.0.0.1:43851/
ui_b: http://127.0.0.1:53007/
claim: dial+expose+link splices HTTP from peer-a local bind to peer-b http.server
```

Must-see signals: `dial.status=connected`, `peers-a` lists `peer-b`, `http_status=200`, `RESULT.txt` → `PASS`.

## Auto-connect note

`connect-mode lan` / `auto` may discover peers via mDNS on a real LAN. This demo uses **`--no-mdns` + explicit dial** so the proof is deterministic on `127.0.0.1`. Links are never created automatically — UI **Link** / `nwctl link` still required.
