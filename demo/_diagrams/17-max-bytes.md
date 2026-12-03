```mermaid
sequenceDiagram
  participant C as client
  participant A as peer-a
  participant B as peer-b
  A->>A: tap max-bytes 32
  C->>A: oversized POST
  A-->>A: filter_max_bytes audit
  Note over A: transfer capped / stream closes
```
