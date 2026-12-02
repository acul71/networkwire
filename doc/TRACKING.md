# NetworkWire Tracking Board

**Source of truth for build order.** The long-form vision lives in [networkwire_concept_architecture_reference.md](networkwire_concept_architecture_reference.md); this board decides what ships when.

| Field | Value |
|---|---|
| Path | B (Appendix-driven, re-scoped) |
| Primary MVP | **Agent mesh** |
| Stack pin | `libp2p>=0.8.3` (see [research_notes.md](research_notes.md)) |
| Last updated | 2026-12-03 (SP1 implemented) |

## Status legend

`todo` · `active` · `blocked` · `done` · `deferred`

## Master board

| ID | Name | Status | Depends on | Doc |
|---|---|---|---|---|
| SP0 | Upstream research gate | **done** | — | [research_notes.md](research_notes.md) |
| SP1 | Agent Mesh MVP | **done** (daemon + nwctl + smoke-local) | SP0 | [mvp_agent_mesh.md](mvp_agent_mesh.md) |
| SP2 | Discovery & topology | todo | SP1 | [subplans/sp02_discovery_topology.md](subplans/sp02_discovery_topology.md) |
| SP3 | Personal patchbay | todo | SP1 (+SP2 preferred) | [subplans/sp03_personal_patchbay.md](subplans/sp03_personal_patchbay.md) |
| SP4 | UDP / media drivers | deferred | SP1, SP2 | [subplans/sp04_udp_media.md](subplans/sp04_udp_media.md) |
| SP5 | TUN/TAP | deferred | SP1, SP2, SP9 | [subplans/sp05_tun_tap.md](subplans/sp05_tun_tap.md) |
| SP6 | Python SDK (`WireNode`) | todo | SP1 proven | [subplans/sp06_python_sdk.md](subplans/sp06_python_sdk.md) |
| SP7 | Inline filters (“DSP”) | todo | SP1 | [subplans/sp07_inline_filters.md](subplans/sp07_inline_filters.md) |
| SP8 | Visual patchbay UI | deferred | SP2, SP3 | [subplans/sp08_patchbay_ui.md](subplans/sp08_patchbay_ui.md) |
| SP9 | AuthZ hardening | todo (design parallel to SP1) | SP1 | [subplans/sp09_authz_hardening.md](subplans/sp09_authz_hardening.md) |

## Suggested sequence

1. SP0 research — **done**
2. SP1 Agent Mesh MVP (implement next)
3. SP1 allowlist + stable identity (overlaps SP9 minimum)
4. SP2 discovery / WAN ladder
5. Choose wedge: SP7 (agent debug) · SP6 (SDK) · SP3 (human UX)
6. Keep SP4 / SP5 / SP8 deferred until real user pull

## Non-goals until later

- Multi-gigabit L2 switching
- TUN as default path
- Browser UI before `nwctl` works
- QUIC datagrams as hard dependency
- DHT-only WAN without bootstrap/relay

## Research clones

Shallow clones under `vendor/` (gitignored). Re-clone if missing:

```bash
mkdir -p vendor && cd vendor
git clone --depth 1 --branch main https://github.com/libp2p/py-libp2p.git
git clone --depth 1 https://github.com/acul71/peer-lm.git
git clone --depth 1 https://github.com/sumanjeet0012/universal-connectivity.git
```
