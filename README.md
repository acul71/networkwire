# NetworkWire

PipeWire-inspired peer-to-peer **service patchbay** on [py-libp2p](https://github.com/libp2p/py-libp2p).

**Build order / status:** [doc/TRACKING.md](doc/TRACKING.md)  
**Agent Mesh MVP design:** [doc/mvp_agent_mesh.md](doc/mvp_agent_mesh.md)  
**Demos (with proof logs):** [demo/README.md](demo/README.md)

## SP1 quick start

```bash
uv sync
# Terminal B — provider
networkwired --ipc /tmp/nw-b.sock --listen /ip4/127.0.0.1/tcp/0
nwctl --ipc /tmp/nw-b.sock expose --name echo --driver tcp-out --target 127.0.0.1:PORT --json

# Terminal A — agent side
networkwired --ipc /tmp/nw-a.sock --listen /ip4/127.0.0.1/tcp/0
nwctl --ipc /tmp/nw-a.sock dial '<multiaddr from B>' --json
nwctl --ipc /tmp/nw-a.sock link '<peerB>:echo' --local tcp:127.0.0.1:0 --json
```

Smokes / tests:

```bash
uv sync
./scripts/smoke-local.sh
./scripts/smoke-discovery.sh   # GossipSub find-ports
./scripts/smoke-relay-local.sh # Circuit Relay v2 3-process
./scripts/smoke-udp.sh         # udp: round-trip
uv run pytest
```

```bash
networkwired --ui-port 8787   # SP8+ SVG/WS patchbay
networkwired --trust-mode strict --trust-store ./trust.json --allowlist …
nwctl grant secret --peer 12D3KooW... --ttl 3600
nwctl scene-save lab          # SP3
nwctl tap <link_id> --filter tap --path /tmp/nw.pcap  # SP7
nwctl acl-set pg-staging --peer 12D3KooW...           # SP9
```

Depth demos: [11-graph-ui](demo/11-graph-ui/), [12-dns-udp](demo/12-dns-udp/), [13-rtp-ffmpeg](demo/13-rtp-ffmpeg/) · Trust: [doc/trust_model.md](doc/trust_model.md) · UDP: [doc/udp_semantics.md](doc/udp_semantics.md)

Connect modes: [doc/connect_modes.md](doc/connect_modes.md) · Tracker: [doc/TRACKING.md](doc/TRACKING.md)
