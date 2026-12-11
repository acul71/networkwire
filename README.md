# NetworkWire

PipeWire-inspired peer-to-peer **service patchbay** on [py-libp2p](https://github.com/libp2p/py-libp2p).

**Why:** [doc/WHY.md](doc/WHY.md) · **License:** [MIT](LICENSE)  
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
nw-mcp --ipc /tmp/nw-a.sock   # SP10 stdio MCP
nwctl grant secret --peer 12D3KooW... --ttl 3600
nwctl scene-save lab          # SP3
nwctl tap <link_id> --filter max-bytes --max-bytes 65536
nwctl acl-set pg-staging --peer 12D3KooW...           # SP9
```

Agent skill: [`.cursor/skills/networkwire`](.cursor/skills/networkwire/SKILL.md) · httpx: `nw://mesh/<peer>/<port>/…`  
Depth demos: [11](demo/11-graph-ui/)–[17](demo/17-max-bytes/) · Trust: [doc/trust_model.md](doc/trust_model.md) · UDP: [doc/udp_semantics.md](doc/udp_semantics.md)

WAN lab (placeholders only): [doc/ops-wan-lab.md](doc/ops-wan-lab.md) · private env: [ops/](ops/)  
Connect modes: [doc/connect_modes.md](doc/connect_modes.md) · Tracker: [doc/TRACKING.md](doc/TRACKING.md)
