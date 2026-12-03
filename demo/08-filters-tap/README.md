# 08 — Filters / tap (SP7)

TCP splice + `nwctl tap` writes a non-empty capture while HTTP still returns 200.

## Sketch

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

Canonical source: [`demo/_diagrams/08-filters-tap.md`](../_diagrams/08-filters-tap.md).

## Run

```bash
./demo/08-filters-tap/run.sh
```

## Expected output

```text
demo: 08-filters-tap
result: PASS
http_status: 200
tap_bytes: 1027          # > 0
claim: nwctl tap writes non-empty capture while HTTP 200 through link
```
