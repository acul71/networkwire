# SP8 — Visual Patchbay UI

**Status:** deferred  
**Depends on:** SP2, preferably SP3

## Problem

Humans want Helvum/qpwgraph-style drag-and-drop wiring.

## Adds

- Local WebSocket API mirroring topology graph
- Browser editor (React Flow / LiteGraph or similar)
- UI actions map 1:1 to control RPCs / `nwctl`

## Entry criteria

- SP2 topology feed exists; agent CLI already validates control semantics

## Exit criteria

- Drag-link creates the same wire as `nwctl link`
- Live update when peers join/leave
