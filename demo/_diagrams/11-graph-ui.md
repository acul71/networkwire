```mermaid
sequenceDiagram
  participant BR as Browser
  participant A as peer-a (--ui-port)
  participant B as peer-b
  B->>B: expose echo-http
  A->>B: dial
  BR->>A: GET / + /static/patchbay.*
  BR->>A: GET /ws/topology
  A-->>BR: topology JSON (peer-b listed)
  Note over BR: drag OUT → local bind = POST /api/link
```
