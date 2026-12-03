```mermaid
sequenceDiagram
  participant C as clients x10
  participant H as peer-hub
  participant R as room_server
  H->>R: expose room-chat tcp-out
  C->>H: dial + link x10
  C->>R: cN: hello-from-N
  R-->>C: broadcast to other 9
```
