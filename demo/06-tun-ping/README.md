# 06 — TUN (SP5)

Proves TUN open + `tun-out` expose when `CAP_NET_ADMIN` is available. Without privilege, use `ALLOW_SKIP=1` for an honest `SKIP` (exit 0).

## Sketch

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

Canonical source: [`demo/_diagrams/06-tun-ping.md`](../_diagrams/06-tun-ping.md).

## Run

```bash
ALLOW_SKIP=1 ./demo/06-tun-ping/run.sh   # CI / unprivileged
# or with capabilities:
./demo/06-tun-ping/run.sh
```

## Expected output (unprivileged)

```text
demo: 06-tun-ping
result: SKIP
reason: no CAP_NET_ADMIN or /dev/net/tun
claim: tun-out requires privilege; skipped by ALLOW_SKIP=1
```

## Expected output (privileged)

```text
result: PASS
exposed_tun0: True
claim: CAP_NET_ADMIN can open TUN; tun-out port exposed …
```
