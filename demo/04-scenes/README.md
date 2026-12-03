# 04 — Scenes (SP3)

`scene-save` → daemon restart → `scene-load` restores the expose list.

## Sketch

```mermaid
sequenceDiagram
  participant Daemon as networkwired
  participant Scene as scene lab
  Note over Daemon: both peers up, dial, expose svc-a
  Daemon->>Scene: scene-save lab
  Note over Daemon: daemon restart
  Daemon->>Daemon: expose list empty
  Daemon->>Scene: scene-load lab
  Scene-->>Daemon: svc-a restored
  Note over Daemon: PASS restored_port svc-a
```

Canonical source: [`demo/_diagrams/04-scenes.md`](../_diagrams/04-scenes.md).

## Run

```bash
./demo/04-scenes/run.sh
```

## Expected output

```text
demo: 04-scenes
result: PASS
scene: lab
restored_port: svc-a
claim: scene-save/load restores expose list across daemon restart
```

Must-see: ports empty after restart, `svc-a` present after `scene-load`.
