# Why NetworkWire

Agents and people need **ephemeral, named access** to services on other machines — an LLM API, an MCP tool host, a camera feed, a database — without rewriting firewall rules, living inside a full VPN, or documenting one more fragile `ssh -L`.

PipeWire and JACK already solved the analogous problem for audio: devices expose **ports**, a patchbay makes **links**, DSP sits inline, and the graph changes live. NetworkWire applies that model to networking on [py-libp2p](https://github.com/libp2p/py-libp2p): peers are nodes, named services are ports, `nwctl` / `nw-mcp` / a visual board wire them together, then tear the wire down.

## What it is for

- **Agent mesh:** a coding agent on laptop A discovers `llama-api` on peer B, opens a local `127.0.0.1` endpoint, calls it, unlinks.
- **Personal patchbay:** save/restore scenes; tap, throttle, or cap bytes on a live link.
- **Room hubs later:** many clients link into one exposed hub; fan-out stays in the application (chat / media-shaped frames), not a full-mesh of NetworkWire links.

## What it is not

Not a replacement for Tailscale/WireGuard as a whole-network overlay. Not a hosted SFU or WebRTC product. It is a **service patchbay**: unicast links between named ports, with discovery, relay, authz, and agent-facing control on top.

## Where to read next

| Doc | Role |
|---|---|
| [TRACKING.md](TRACKING.md) | What shipped / what is next |
| [mvp_agent_mesh.md](mvp_agent_mesh.md) | Agent Mesh MVP design |
| [networkwire_concept_architecture_reference.md](networkwire_concept_architecture_reference.md) | Long-form vision |
| [../demo/README.md](../demo/README.md) | Runnable proofs |
