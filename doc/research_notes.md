# SP0 Research Notes

Local shallow clones (gitignored): `vendor/py-libp2p`, `vendor/peer-lm`, `vendor/universal-connectivity`.

Reviewed: 2026-12-03 against py-libp2p `main` @ `15982b2` (reports version **0.8.3**).

## Dependency pin decision

**Pin `libp2p>=0.8.3` from PyPI for SP1.**

- Cloned `main` matches the 0.8.3 line closely enough for MVP host/stream/mDNS work.
- Escape hatch (same as peer-lm): editable install from `vendor/py-libp2p` or `git+https://github.com/libp2p/py-libp2p.git` if a fix is needed before the next release.
- Do **not** require unreleased `main` for Agent Mesh MVP.

---

## 1. py-libp2p — APIs for SP1

### Host + identity

```python
from pathlib import Path
from libp2p import new_host
from libp2p.crypto.keystore import FileSystemKeyStore

store = FileSystemKeyStore(Path.home() / ".config" / "networkwire" / "keystore")
host = new_host(keystore=store, identity_name="default", enable_mDNS=True)
```

- Prefer `FileSystemKeyStore` over peer-lm’s custom protobuf file helper for NetworkWire (first-party API).
- Lifecycle: `async with host.run(listen_addrs=...), trio.open_nursery() as nursery`.
- Always start peerstore cleanup: `nursery.start_soon(host.get_peerstore().start_cleanup_task, 60)`.

### Streams (data / control plane)

Canonical pattern from `examples/echo/echo.py`:

- Register: `host.set_stream_handler(TProtocol("/networkwire/..."), handler)`
- Dial: `stream = await host.new_stream(peer_id, [PROTOCOL_ID])`
- I/O: `await stream.read(...)` / `await stream.write(...)` / `await stream.close()`
- Connect by multiaddr: `info_from_p2p_addr` → `await host.connect(info)`

Helpers worth using: `find_free_port`, `get_available_interfaces`, `get_optimal_binding_address` from `libp2p.utils.address_validation`.

### Discovery / NAT (SP1 vs later)

| Capability | Status in 0.8.3 | NetworkWire phase |
|---|---|---|
| TCP / QUIC / WebSocket | Done | SP1: TCP (+ optional QUIC listen) |
| mDNS | Done (`enable_mDNS=True`) | SP1 optional LAN |
| Circuit Relay v2 + DCUtR | Done; see `examples/nat/` | SP2 |
| Rendezvous | Done | SP2 optional |
| Kademlia DHT | Done (gaps remain vs full spec) | SP2+ |
| GossipSub | Done; demos under `examples/pubsub/` | SP2 topology |
| RequestResponse helper | Available (peer-lm uses it) | Optional for control RPC; raw streams fine for MVP |

Reference trees: `examples/echo`, `examples/mDNS`, `examples/nat`, `examples/circuit_relay`, `examples/request_response`.

---

## 2. peer-lm — copy vs avoid

**What it is:** OpenAI-compatible localhost HTTP gateway → libp2p request/response (`/peer-lm/caps|infer`) to a remote engine. Closest *demo* to Agent mesh LLM offload; **not** a generic patchbay.

### Copy (patterns)

- PeerID **allowlist** (empty = allow-all for dev only).
- Connect modes: `manual | lan | relay | auto` with auto ladder **mDNS → circuit/DCUtR → stay on relay** (`docs/CONNECT_AUTO.md`, `python/src/peer_lm/connect.py`).
- YAML config + Typer CLI split.
- Trio-native daemon; smoke scripts for local and relay.
- Module split: `network` / `connect` / `cli` / identity.
- Relay wiring sketch in `network.py`: `CircuitV2Protocol`, `CircuitV2Transport`, `RelayDiscovery`, `DCUtRProtocol`, `background_trio_service`.

### Avoid (product / protocol)

- Do **not** adopt `/peer-lm/caps|infer` as NetworkWire’s data plane.
- Do **not** make “OpenAI gateway” the core abstraction — NetworkWire exposes **typed ports + byte splice**.
- Do **not** treat CBOR request/response as the only IPC style; SP1 needs long-lived bidirectional pumps for TCP.
- Identity: prefer upstream `FileSystemKeyStore` unless interop with peer-lm key files is an explicit goal.

### Differentiation one-liner

| | peer-lm | NetworkWire |
|---|---|---|
| Unit of work | Infer/caps RPC | Port + Link |
| Local UX | Fixed OpenAI HTTP facade | Ephemeral `tcp-in` / any `tcp-out` |
| Agent verb | “talk to a model” | `expose` / `link` / `unlink` any service |

---

## 3. universal-connectivity (`py-peer/`) — SP2 lessons

- Multi-transport chat peer (`libp2p>=0.8.1`, Trio, Textual UI, Tornado API).
- GossipSub + DHT + `BootstrapDiscovery` after pubsub is ready (`core/headless.py`).
- Public bootstrap multiaddrs in `core/constants.py` (`bootstrap.libp2p.io`).
- Resource bounds on gossip/queues (`MAX_GOSSIP_MESSAGE_BYTES`, topic history caps) — copy the *discipline* for topology ads.
- Not a tunnel: no localhost splice; useful for connectivity/pubsub only.

For NetworkWire SP2: start GossipSub before bootstrap dials; bound topology message size; consider private bootstrap/relay rather than depending on public IPFS bootstraps for a private mesh.

---

## 4. Implications locked into MVP design

1. SP1 data plane = **raw multiplexed streams** + local TCP splice (echo-style), not peer-lm RR.
2. SP1 control = dedicated stream protocol (JSON/CBOR RPC) or local IPC socket to daemon; mesh control can wait.
3. SP1 security = allowlist PeerIDs (peer-lm pattern).
4. SP2 = adopt peer-lm-style `auto` ladder + UC-style GossipSub topology with size limits.
5. Dependency: **`libp2p>=0.8.3`**.
