# NetworkWire Tracking Board

**Source of truth for build order.** The long-form vision lives in [networkwire_concept_architecture_reference.md](networkwire_concept_architecture_reference.md); this board decides what ships when.

| Field | Value |
|---|---|
| Path | B (Appendix-driven, re-scoped) |
| Primary MVP | **Agent mesh** |
| Stack pin | `libp2p>=0.8.3` (see [research_notes.md](research_notes.md)) |
| Last updated | 2026-12-03 (SP0–SP9 + Depth + Agent autonomy + Room hub local) |

## Status legend

`todo` · `active` · `blocked` · `done` · `deferred`

## Master board

| ID | Name | Status | Depends on | Doc |
|---|---|---|---|---|
| SP0 | Upstream research gate | **done** | — | [research_notes.md](research_notes.md) |
| SP1 | Agent Mesh MVP | **done** | SP0 | [mvp_agent_mesh.md](mvp_agent_mesh.md) |
| SP2 | Discovery & topology | **done** | SP1 | [subplans/sp02_discovery_topology.md](subplans/sp02_discovery_topology.md) · [connect_modes.md](connect_modes.md) |
| SP3 | Personal patchbay | **done** (scenes save/load/list) | SP1 | [subplans/sp03_personal_patchbay.md](subplans/sp03_personal_patchbay.md) |
| SP4 | UDP / media drivers | **done** (`udp-out` length-prefixed) | SP1, SP2 | [subplans/sp04_udp_media.md](subplans/sp04_udp_media.md) |
| SP5 | TUN/TAP | **done** (Linux `tun-out`; needs CAP_NET_ADMIN) | SP1, SP9 | [subplans/sp05_tun_tap.md](subplans/sp05_tun_tap.md) |
| SP6 | Python SDK (`WireNode`) | **done** (`EmbeddableNode` + httpx `nw://`) | SP1 | [subplans/sp06_python_sdk.md](subplans/sp06_python_sdk.md) |
| SP7 | Inline filters (“DSP”) | **done** (tap/throttle/chaos/max-bytes) | SP1 | [subplans/sp07_inline_filters.md](subplans/sp07_inline_filters.md) |
| SP8 | Visual patchbay UI | **done** (`--ui-port` HTTP + WS patchbay) | SP2, SP3 | [subplans/sp08_patchbay_ui.md](subplans/sp08_patchbay_ui.md) |
| SP9 | AuthZ hardening | **done** (trust modes, grants, signed topology) | SP1 | [subplans/sp09_authz_hardening.md](subplans/sp09_authz_hardening.md) · [trust_model.md](trust_model.md) |

## Depth (Path B exit criteria beyond MVP)

MVP board rows stay **done**; these deepen the three thin exit areas without renumbering SPs.

| ID | Focus | Status | Notes |
|---|---|---|---|
| SP9+ | Harder AuthZ | **done** | `--trust-mode open\|allowlist\|strict`, `--trust-store`, `nwctl grant` TTL, topology verify on receive, [trust_model.md](trust_model.md), `tests/test_security.py` |
| SP8+ | Graph UI | **done** | `/ws/topology` push + SVG drag-link patchbay (`static/patchbay.*`), demo [11-graph-ui](../demo/11-graph-ui/) |
| SP4+ | Richer media demos | **done** | `smoke-udp` round-trip; demos [12-dns-udp](../demo/12-dns-udp/), [13-rtp-ffmpeg](../demo/13-rtp-ffmpeg/); [udp_semantics.md](udp_semantics.md) |

## Agent autonomy

| ID | Focus | Status | Notes |
|---|---|---|---|
| SP10 | `nw-mcp` + skill | **done** | stdio MCP over IPC; [`.cursor/skills/networkwire`](../.cursor/skills/networkwire/SKILL.md); [agent_skill.md](agent_skill.md); demo [14-mcp-tools](../demo/14-mcp-tools/) |
| SP6+ | httpx `nw://` | **done** | [`NetworkWireTransport`](../src/networkwire/http.py) daemon-assisted link pool; demo [15-httpx-nw](../demo/15-httpx-nw/) |
| — | `stdio-out` driver | **done** | process stdin/stdout splice; demo [16-stdio-pipeline](../demo/16-stdio-pipeline/) |
| SP7+ | `max-bytes` filter | **done** | hard transfer cap + `filter_max_bytes` audit; demo [17-max-bytes](../demo/17-max-bytes/) |

## Room hub (N→1)

Local dry-run before WAN. NetworkWire opens unicast links only; fan-out lives in the room app behind `tcp-out`.

| Demo | Status | Notes |
|---|---|---|
| [18-room-hub-chat](../demo/18-room-hub-chat/) | **done** (local, N=10) | line chat broadcast; `CLIENTS=` override |
| [19-room-hub-media](../demo/19-room-hub-media/) | **done** (local, N=10) | length-prefixed frame hub (SFU-shaped, not WebRTC) |
| Next | **todo** | IONOS via [ops-wan-lab.md](ops-wan-lab.md) § “Next: room hub over relay” |

## Smokes

```bash
uv sync   # keeps pytest via [tool.uv] default-groups = ["dev"]
./scripts/smoke-local.sh
./scripts/smoke-discovery.sh
./scripts/smoke-relay-local.sh
./scripts/smoke-udp.sh         # real udp: round-trip
uv run pytest
```

## Demos

SP-by-SP proof runners with timestamped logs: [demo/README.md](../demo/README.md) (`01`–`19`).

```bash
uv sync
./demo/01-two-peer-link/run.sh
# … see demo/README.md for the full suite / run-all loop
./demo/18-room-hub-chat/run.sh
./demo/19-room-hub-media/run.sh
```

UI: `networkwired --ui-port 8787` then open `http://127.0.0.1:8787/` (WebSocket graph patchbay).

## WAN / private lab

Public checklist (no real PeerIDs/hosts): [ops-wan-lab.md](ops-wan-lab.md).  
Fill [`ops/private.env.example`](../ops/private.env.example) → gitignored `ops/private.env`.  
Room-hub WAN reuse is sketched there as the next lab step after local demos 18/19.

## Research clones

Shallow clones under `vendor/` (gitignored). See [research_notes.md](research_notes.md).
