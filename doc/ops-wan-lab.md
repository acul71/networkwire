# WAN lab checklist (IONOS relay + inference + pi)

Public runbook with **placeholders only**. Put real PeerIDs, IPs, and multiaddrs in gitignored files under `ops/` (see below). Never commit those values.

## Roles

| Role | Where | Job |
|---|---|---|
| **Relay** | IONOS VPS | Circuit Relay v2 hop (`--role relay`) |
| **Provider** | Same VPS *or* a machine that can reach Strata | `expose` the inference HTTP API |
| **Agent** | Laptop | `networkwired` + `nwctl` / `nw-mcp` + pi |

```text
pi / curl  →  127.0.0.1:LOCAL  →  agent peer  --relay-->  provider peer  →  127.0.0.1:STRATA
                                    ↑
                              IONOS relay hop
```

## Private files (gitignored)

```bash
cp ops/private.env.example ops/private.env
cp doc/ops-wan-lab.md ops/private.md   # optional: annotate with your real values locally
# then edit ops/private.env — never commit
set -a && source ops/private.env && set +a
```

Expected vars (names only in git):

| Variable | Meaning |
|---|---|
| `RELAY_HOST` | Public IPv4/IPv6 of the VPS |
| `RELAY_TCP_PORT` | Listen port (e.g. `4001`) |
| `RELAY_MULTIADDR` | Full `/ip4/…/tcp/…/p2p/…` printed by the relay |
| `PEER_PROVIDER` | Provider PeerID |
| `STRATA_HOST` / `STRATA_PORT` | Where the inference HTTP API listens **on the provider host** |
| `IPC_AGENT` / `IPC_PROVIDER` | Unix sockets for `nwctl` / `nw-mcp` |
| `NW_KEY_DIR_*` | Persistent key dirs (stable PeerIDs across reboots) |

## 1. Firewall / VPS

- Open **only** the relay TCP port to the world (or to your home IP).
- Keep Strata bound to `127.0.0.1` on the provider host; NetworkWire does the WAN path.

## 2. Start relay (IONOS)

```bash
networkwired --role relay \
  --listen "/ip4/0.0.0.0/tcp/${RELAY_TCP_PORT}" \
  --key-dir "${NW_KEY_DIR_RELAY}" \
  --identity-name relay
```

Copy the printed `relay=/ip4/…/tcp/…/p2p/…` into `RELAY_MULTIADDR`.  
If the log shows a private `/ip4/10.…` listen addr, rewrite the multiaddr with `RELAY_HOST` (public IP) before clients use it.

## 3. Start provider (next to Strata)

Assumes Strata (or any OpenAI-compatible HTTP server) is already up on `${STRATA_HOST}:${STRATA_PORT}`.

```bash
networkwired --ipc "${IPC_PROVIDER}" \
  --listen /ip4/0.0.0.0/tcp/0 \
  --key-dir "${NW_KEY_DIR_PROVIDER}" \
  --node-name provider \
  --connect-mode manual \
  --relay "${RELAY_MULTIADDR}" \
  --reserve-relay \
  --no-mdns \
  --trust-mode allowlist   # tighten later with --allowlist / strict
```

Wait for log line about relay reservation. Then:

```bash
nwctl --ipc "${IPC_PROVIDER}" info --json   # → PEER_PROVIDER
nwctl --ipc "${IPC_PROVIDER}" expose \
  --name strata-api \
  --driver tcp-out \
  --target "${STRATA_HOST}:${STRATA_PORT}" \
  --media-type tcp/stream \
  --tag llm --json
```

Optional scene so reboot is cheap:

```bash
nwctl --ipc "${IPC_PROVIDER}" scene-save strata-lab --json
```

## 4. Start agent peer (laptop)

```bash
networkwired --ipc "${IPC_AGENT}" \
  --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "${NW_KEY_DIR_AGENT}" \
  --node-name agent-laptop \
  --connect-mode manual \
  --relay "${RELAY_MULTIADDR}" \
  --dial-via-relay \
  --no-mdns
```

Wire the API:

```bash
nwctl --ipc "${IPC_AGENT}" find-ports --name strata-api --remote-only --json
# if topology is slow, dial is often implicit via relay+link; otherwise:
# nwctl --ipc "${IPC_AGENT}" dial "${PROVIDER_CIRCUIT_MULTIADDR}" --json

LINK_JSON="$(nwctl --ipc "${IPC_AGENT}" link "${PEER_PROVIDER}:strata-api" \
  --local tcp:127.0.0.1:0 --json)"
# LOCAL_ENDPOINT from LINK_JSON — point pi / curl / OpenAI base_url here
```

Smoke without pi:

```bash
curl -sS "http://${LOCAL_ENDPOINT}/v1/models"   # path depends on Strata
```

## 5. pi + nw-mcp

```bash
nw-mcp --ipc "${IPC_AGENT}"
```

Configure pi (or Cursor) to run that MCP command. Prefer the project skill [`.cursor/skills/networkwire/SKILL.md`](../.cursor/skills/networkwire/SKILL.md):

1. `list_mesh_ports` / find `strata-api`
2. `create_wire` → note `local_endpoint`
3. Talk to Strata at that localhost URL
4. `remove_wire` when done (no orphan links)

Optional guardrail:

```bash
nwctl --ipc "${IPC_AGENT}" tap "${LINK_ID}" --filter max-bytes --max-bytes 1048576 --json
```

## 6. Trust hardening (after first green path)

1. Collect `pubkey=` lines from daemon stdout into a shared trust-store JSON (PeerID → hex).
2. Restart with `--trust-mode allowlist --allowlist PEER_A,PEER_B` then try `strict` + `--trust-store`.
3. `nwctl grant strata-api --peer "${PEER_AGENT}" --ttl 86400` if you lock the port ACL.

## 7. Failure drills (worth one pass each)

| Fault | Expect |
|---|---|
| Stop relay | new links fail; document error text for the agent skill |
| Stop Strata | link may still open; HTTP to local bind fails |
| Wrong PeerID / ACL | `deny_link` in audit |
| Forget `unlink` | local port stays bound — skill must clean up |

## Sanity vs local demos

| Proof | Local | This lab |
|---|---|---|
| TCP splice | demo `01` | curl → Strata via link |
| Relay | demo `03` | IONOS hop |
| MCP | demo `14` | pi + `nw-mcp` |
| AuthZ | demo `10` / trust modes | allowlist/strict on WAN |
| Room hub N→1 | demos `18` / `19` (N=10) | next section |

## Next: room hub over relay

Local dry-runs: [demo/18-room-hub-chat](../demo/18-room-hub-chat/) and [demo/19-room-hub-media](../demo/19-room-hub-media/). Same pattern on WAN — placeholders only:

1. On the **provider** (next to the room process), expose instead of (or in addition to) Strata:

```bash
# room_server.py / frame_hub.py already listening on 127.0.0.1:ROOM_PORT
nwctl --ipc "${IPC_PROVIDER}" expose \
  --name room-chat \
  --driver tcp-out \
  --target "127.0.0.1:${ROOM_PORT}" --json
# or: --name room-media …
```

2. On each **agent** laptop (or process), up to ~10 clients:

```bash
networkwired --ipc "${IPC_AGENT}" … --relay "${RELAY_MULTIADDR}" --dial-via-relay --no-mdns
nwctl --ipc "${IPC_AGENT}" link "${PEER_PROVIDER}:room-chat" --local tcp:127.0.0.1:0 --json
```

3. Point chat/frame clients at each agent’s `local_endpoint`. Scale toward 10 when the relay path is green.

Optional later: LiveKit (or similar) behind `expose` instead of `frame_hub.py`; py-libp2p WebRTC as underlay is separate from this hub.

## Do not put in git

- Real `RELAY_MULTIADDR`, PeerIDs, hostnames, API keys, Strata tokens
- `ops/private.env`, `ops/private.md`, key dirs under `ops/keys/`
