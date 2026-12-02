# SP7 — Inline Filters (“DSP”)

**Status:** todo  
**Depends on:** SP1

## Problem

Agents/operators need temporary taps, rate limits, or inspect nodes on live wires without restarting peers.

## Adds

- `FilterNode` SDK: `in → async process(chunk) → out`
- Built-ins: tap/PCAP, throttle, chaos (latency/loss)
- `nwctl tap <link_id> --filter ... --duration ...`

## Entry criteria

- Stable link_id lifecycle from SP1

## Exit criteria

- Temporary HTTP inspect tap on an agent-created wire
- Clean removal restores direct path or tears down filter chain safely
