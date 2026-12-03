# SP8 — Visual Patchbay UI

**Status:** done (SP8+ depth)
**Depends on:** SP2, preferably SP3

## Problem

Humans want Helvum/qpwgraph-style drag-and-drop wiring.

## Adds

- Local WebSocket API mirroring topology graph (`GET /ws/topology`)
- Static SVG patchbay (`ui/static/patchbay.js`) — no in-repo npm app
- UI actions map 1:1 to control RPCs / `nwctl` (`POST /api/link`, `/api/unlink`)

## Entry criteria

- SP2 topology feed exists; agent CLI already validates control semantics

## Exit criteria

- Drag-link creates the same wire as `nwctl link`
- Live update when peers join/leave

## Depth exit notes (SP8+)

- Served from Trio UI server; peers appear over WS without full page reload
- Proof: [`demo/11-graph-ui`](../../demo/11-graph-ui/) (`KEEP=1` for manual drag)
