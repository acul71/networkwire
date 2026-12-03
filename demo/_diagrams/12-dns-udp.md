```mermaid
sequenceDiagram
  participant C as PC_1 client
  participant A as peer-a
  participant B as peer-b
  participant D as dns_responder
  B->>D: udp-out expose
  A->>B: dial + link udp:
  C->>A: DNS A query
  A->>B: length-prefixed frames
  B->>D: UDP datagram
  D-->>C: A 127.0.0.1
```
