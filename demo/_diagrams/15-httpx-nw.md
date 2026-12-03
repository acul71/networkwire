```mermaid
sequenceDiagram
  participant Py as httpx client
  participant A as peer-a
  participant B as peer-b
  participant H as http.server
  B->>H: tcp-out expose
  A->>B: dial
  Py->>A: nw://mesh/peer/echo-http/
  A->>A: auto link
  A->>B: data stream
  B->>H: HTTP
  H-->>Py: 200
```
