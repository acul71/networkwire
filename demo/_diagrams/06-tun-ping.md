```mermaid
sequenceDiagram
  participant Runner as run.sh
  participant Daemon as networkwired
  Runner->>Runner: check CAP_NET_ADMIN or /dev/net/tun
  alt privileged
    Daemon->>Daemon: tun-out expose on TUN
    Note over Daemon: PASS tun port exposed
  else unprivileged with ALLOW_SKIP
    Note over Runner: SKIP exit 0 documented
  end
```