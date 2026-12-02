# SP6 — Python SDK (`WireNode`)

**Status:** todo  
**Depends on:** SP1 proven

## Problem

Python apps want an in-process patchable network layer without hardcoding IPs/brokers.

## Adds

- `WireNode` with `InputPort` / `OutputPort` (Trio-native)
- Optional `NetworkWireTransport` for httpx (`*.nw` URLs)
- `AsyncioWireNode` bridge for FastAPI / openai / MCP stacks
- In-memory mock ports for tests

## Entry criteria

- Daemon SP1 APIs stable enough to share protocol IDs and port ads

## Exit criteria

- Sample worker with no hardcoded peer addresses
- Unit tests using mock ports
- Documented asyncio bridge limitations
