```mermaid
sequenceDiagram
  participant C as PC_1 client
  participant A as peer-a
  participant B as peer-b
  participant P as upper.py
  B->>P: stdio-out expose
  A->>B: dial + link tcp:
  C->>A: hello stdio
  A->>B: stream
  B->>P: stdin
  P-->>C: HELLO STDIO
```
