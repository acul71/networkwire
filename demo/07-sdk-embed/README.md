# 07 — SDK embed (SP6)

In-process `EmbeddableNode` + `AsyncioWireNode` bridge (no daemon).

## Sketch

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

Canonical source: [`demo/_diagrams/07-sdk-embed.md`](../_diagrams/07-sdk-embed.md).

## Run

```bash
./demo/07-sdk-embed/run.sh
```

## Expected output

```text
demo: 07-sdk-embed
result: PASS
probe_exit: 0
claim: EmbeddableNode ports + broadcast_json + AsyncioWireNode bridge
```

`probe.json` includes `"ok": true` and a JSON broadcast `{"hello": "sdk"}`.
