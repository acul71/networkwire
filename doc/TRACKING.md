# NetworkWire Tracking Board

**Source of truth for build order.** The long-form vision lives in [networkwire_concept_architecture_reference.md](networkwire_concept_architecture_reference.md); this board decides what ships when.

| Field | Value |
|---|---|
| Path | B (Appendix-driven, re-scoped) |
| Primary MVP | **Agent mesh** |
| Stack pin | `libp2p>=0.8.3` (see [research_notes.md](research_notes.md)) |
| Last updated | 2026-12-03 (SP0–SP9 implemented) |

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
| SP6 | Python SDK (`WireNode`) | **done** (`sdk.EmbeddableNode` + asyncio bridge) | SP1 | [subplans/sp06_python_sdk.md](subplans/sp06_python_sdk.md) |
| SP7 | Inline filters (“DSP”) | **done** (tap/throttle/chaos via `nwctl tap`) | SP1 | [subplans/sp07_inline_filters.md](subplans/sp07_inline_filters.md) |
| SP8 | Visual patchbay UI | **done** (`--ui-port` HTTP poll UI) | SP2, SP3 | [subplans/sp08_patchbay_ui.md](subplans/sp08_patchbay_ui.md) |
| SP9 | AuthZ hardening | **done** (port ACL, audit log, signed topology) | SP1 | [subplans/sp09_authz_hardening.md](subplans/sp09_authz_hardening.md) |

## Smokes

```bash
uv sync   # keeps pytest via [tool.uv] default-groups = ["dev"]
./scripts/smoke-local.sh
./scripts/smoke-discovery.sh
./scripts/smoke-relay-local.sh
./scripts/smoke-udp.sh
uv run pytest
```

## Demos

SP-by-SP proof runners with timestamped logs: [demo/README.md](../demo/README.md) (`01`–`10`).

```bash
uv sync
./demo/01-two-peer-link/run.sh
# … see demo/README.md for the full suite / run-all loop
```

UI: `networkwired --ui-port 8787` then open `http://127.0.0.1:8787/`.

## Research clones

Shallow clones under `vendor/` (gitignored). See [research_notes.md](research_notes.md).
