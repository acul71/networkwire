# NetworkWire

PipeWire-inspired peer-to-peer **service patchbay** on [py-libp2p](https://github.com/libp2p/py-libp2p).

**Build order / status:** [doc/TRACKING.md](doc/TRACKING.md)  
**Agent Mesh MVP design:** [doc/mvp_agent_mesh.md](doc/mvp_agent_mesh.md)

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

Smoke: `./scripts/smoke-local.sh`
