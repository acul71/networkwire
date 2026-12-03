```mermaid
sequenceDiagram
  participant C as clients x10
  participant H as peer-hub
  participant F as frame_hub
  H->>F: expose room-media tcp-out
  C->>H: dial + link x10
  C->>F: length-prefixed frame
  F-->>C: fan-out to other 9
```
