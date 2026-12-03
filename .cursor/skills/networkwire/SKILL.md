---
name: networkwire
description: >-
  Wire NetworkWire mesh peers with nwctl --json or nw-mcp tools: discover ports,
  expose/link, tap/max-bytes guardrails, and always unlink. Use when the user
  mentions NetworkWire, nwctl, nw-mcp, mesh ports, or peer patchbay links.
---

# NetworkWire agent workflow

## Prefer machine-readable control

- CLI: `nwctl --ipc <sock> <cmd> --json`
- MCP: `nw-mcp --ipc <sock>` tools (`list_mesh_ports`, `create_wire`, `expose_local_port`, `insert_filter`, `remove_wire`) and resource `nw://topology`

Daemon must already be running (`networkwired --ipc …`).

## Standard flow

1. **Discover** — `nwctl peers --json` / `find-ports` or MCP `list_mesh_ports`.
2. **Expose** (provider) — `expose --name <id> --driver tcp-out|udp-out|stdio-out --target …`.
3. **Dial** if needed — `nwctl dial '<multiaddr>' --json`.
4. **Link** (consumer) — `link '<peer_id>:<port>' --local tcp:127.0.0.1:0 --json` (or MCP `create_wire`). Note `local_endpoint`.
5. **Use** the service at `local_endpoint` (curl/httpx/`nw://` transport).
6. **Guardrail** (optional) — `tap <link_id> --filter max-bytes --max-bytes N`.
7. **Cleanup** — `unlink <link_id>` / MCP `remove_wire`. Never leave orphan links.

## Rules

- Always pass `--json` when parsing CLI output.
- Prefer PeerID + port name over hardcoding IPs.
- Trust modes (`--trust-mode allowlist|strict`) may deny unknown peers — check audit.
- UDP is length-prefixed over streams (see `doc/udp_semantics.md`), not transparent LAN UDP.
