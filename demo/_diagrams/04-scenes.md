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