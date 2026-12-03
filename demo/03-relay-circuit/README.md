# 03 — Relay circuit (SP2)

Local Circuit Relay v2: relay + provider reserve + client dial-via-relay → HTTP 200 through the splice.

## Sketch

```mermaid
sequenceDiagram
  participant Client as client peer
  participant Relay as relay peer
  participant Provider as provider peer
  participant Http as HTTP backend
  participant Curl as curl
  Note over Relay,Provider: relay reserves circuit slot
  Client->>Relay: dial-via-relay (Circuit v2)
  Relay->>Provider: circuit hop to provider
  Provider->>Http: exposed backend
  Client->>Client: link splice to local bind
  Curl->>Client: GET
  Client->>Relay: stream on circuit
  Relay->>Provider: forward
  Provider->>Http: HTTP
  Http-->>Curl: HTTP 200
```

Canonical source: [`demo/_diagrams/03-relay-circuit.md`](../_diagrams/03-relay-circuit.md).

## Run

```bash
./demo/03-relay-circuit/run.sh
KEEP=1 ./demo/03-relay-circuit/run.sh
```

## Expected output

```text
demo: 03-relay-circuit
result: PASS
http_status: 200
claim: CircuitV2 reserve+dial-via-relay splices HTTP 200
```

Must-see: log line `relay reservation accepted`, then `http_status=200`.
