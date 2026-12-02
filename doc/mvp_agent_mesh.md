# SP1 — Agent Mesh MVP

Product + technical design for the first shippable NetworkWire wedge.

Informed by [research_notes.md](research_notes.md). Vision context: [networkwire_concept_architecture_reference.md](networkwire_concept_architecture_reference.md).

## Problem

A coding agent on peer A needs ephemeral, encrypted access to a service on peer B (LLM HTTP API, MCP server, database, etc.) addressed by **peer + port name**, not by changing IPs or hand-rolled `ssh -L`.

## Success demo (must beat `ssh -L`)

```bash
# Peer B — expose local llama.cpp / Ollama / mock HTTP
nwctl expose --name llama-api --driver tcp-out --target 127.0.0.1:1234 --json

# Peer A — agent creates local listener patched to B
nwctl link <peerB>:llama-api --local tcp:127.0.0.1:0 --json
# → { "link_id": "...", "local_endpoint": "127.0.0.1:54321", "status": "connected" }

curl http://127.0.0.1:54321/v1/models   # or agent OpenAI client

nwctl unlink <link_id> --json
```

Pass criteria:

1. Works on LAN with mDNS or pasted multiaddr.
2. PeerID stable across daemon restart (`FileSystemKeyStore`).
3. Tear-down releases local sockets and libp2p streams.
4. Non-allowlisted peers cannot open data/control streams (dev may use empty allowlist).

## Kill criteria

Stop or re-scope if the LAN two-node TCP patch + JSON CLI is not clearly easier for an agent than documenting one `ssh -L` command.

## Scope

### In

- Daemon: `networkwired`
- CLI: `nwctl --json` (`peers`, `expose`, `link`, `unlink`, `list-ports`)
- Drivers: **`tcp-in` / `tcp-out` only**
- Protocols:
  - `/networkwire/data/1.0.0` — handshake + bidirectional byte splice
  - `/networkwire/control/1.0.0` — mesh RPC (optional if local IPC covers MVP; prefer both: local IPC for CLI, control protocol for remote instruct)
- Local IPC: Unix socket or TCP localhost control API used by `nwctl`
- Identity: `FileSystemKeyStore`
- Discovery: manual multiaddr **and/or** mDNS (`enable_mDNS=True`)
- Security: PeerID allowlist
- Runtime: **Trio** only for daemon core
- Dependency: `libp2p>=0.8.3`

### Out (later sub-plans)

- GossipSub topology mesh (SP2)
- Circuit Relay / DCUtR auto ladder (SP2; patterns from peer-lm)
- UDP / TUN / stdio drivers (SP4/SP5)
- `nw-mcp`, httpx transport, `AsyncioWireNode` (SP6+)
- Inline tap/filters UI (SP7/SP8)
- Full capability tokens (SP9 beyond allowlist)

## Differentiation vs peer-lm

peer-lm = fixed OpenAI gateway + `/peer-lm/caps|infer` RPC.  
NetworkWire MVP = **generic TCP port patchbay** so the same `link` path serves LLM, MCP, Postgres, SSH — agents call `nwctl`, not a single infer protocol.

## Architecture

```text
Agent / curl
    |
    | HTTP to 127.0.0.1:N
    v
networkwired (A) --/networkwire/data/1.0.0--> networkwired (B) --> 127.0.0.1:1234 service
    ^
    | local IPC
 nwctl
```

### Data-plane handshake (sketch)

After dial on `/networkwire/data/1.0.0`, initiator sends a framed header:

```json
{
  "link_id": "lnk-...",
  "src_port": "tcp-in:ephemeral",
  "dst_port": "llama-api",
  "media_type": "tcp/stream"
}
```

Responder validates allowlist + port exists + media compatible, dials local `tcp-out` target, replies `{ "ok": true }`, then both sides run Trio nursery pumps:

`libp2p_stream ↔ local_tcp_stream` (bidirectional).

### Control plane (MVP)

Minimum RPCs: `EXPOSE`, `LIST_PORTS`, `LINK`, `UNLINK`, `INSPECT` (byte counters optional).

`nwctl` talks to **local** daemon first. Remote `LINK` instructing peer B can be: (a) initiator-driven only (A dials B data stream; B only needs exposed ports), which is enough for MVP, or (b) full control RPC. Prefer **(a)** for the spike: expose is local; link is dialer-initiated.

## Suggested package layout (when coding)

```text
networkwire/
  daemon.py          # networkwired entry
  host.py            # new_host + keystore + lifecycle
  ports.py           # Port registry (tcp-in/out)
  splice.py          # trio byte pumps
  protocols/
    data.py
    control.py
  allowlist.py
  cli.py             # nwctl
```

## Implementation checklist

- [x] Project packaging (`pyproject.toml`, Trio, `libp2p>=0.8.3`)
- [x] Host wrapper + keystore identity
- [x] `tcp-out` expose + advertise locally
- [x] `tcp-in` ephemeral listen on `link`
- [x] `/networkwire/data/1.0.0` splice
- [x] `nwctl --json` commands
- [x] Allowlist enforcement
- [x] Two-process LAN smoke script (`scripts/smoke-local.sh`)
- [ ] Document kill-criteria evaluation after first demo (human)

## References

- py-libp2p echo / mDNS / nat examples under `vendor/py-libp2p/examples/`
- peer-lm allowlist + connect modes under `vendor/peer-lm/` (patterns only)
- Tracking: [TRACKING.md](TRACKING.md)
