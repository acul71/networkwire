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