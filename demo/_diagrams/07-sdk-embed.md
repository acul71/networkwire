```mermaid
sequenceDiagram
  participant App as application
  participant Embed as EmbeddableNode
  participant Bridge as AsyncioWireNode
  Note over Embed: no networkwired daemon
  App->>Embed: construct in-process node
  Embed->>Bridge: asyncio bridge attach
  Embed->>Embed: broadcast_json ports
  Bridge-->>App: probe completes
  Note over App: PASS embed + bridge
```