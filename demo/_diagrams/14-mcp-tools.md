```mermaid
sequenceDiagram
  participant Agent as MCP client
  participant MCP as nw-mcp
  participant A as peer-a
  participant B as peer-b
  B->>B: expose echo-http
  A->>B: dial
  Agent->>MCP: list_mesh_ports / create_wire
  MCP->>A: Unix IPC
  A->>B: link
```
