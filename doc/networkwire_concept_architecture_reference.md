# NetworkWire: A PipeWire-Inspired Dynamic Network Patchbay

> **Build order:** This file is the **long-form vision / concept reference**. For what to build next, statuses, and MVP scope, use **[TRACKING.md](TRACKING.md)**. Agent Mesh MVP design: **[mvp_agent_mesh.md](mvp_agent_mesh.md)**. Upstream research: **[research_notes.md](research_notes.md)**.

> **Concept Summary:** **NetworkWire** applies the real-time audio/video routing paradigm of **PipeWire** and **JACK** to peer-to-peer networking using **`py-libp2p`**. Instead of static firewall rules, manual port forwarding, or rigid VPN configs, NetworkWire treats services, interfaces, and transformations as **Nodes** with typed **Ports** that can be dynamically wired together in real time via a decentralized control plane and visual patchbay.

## 1. Core Metaphor & Domain Mapping

In multimedia routing (PipeWire / JACK), audio and video producers expose output ports, consumers expose input ports, DSP plugins sit in the middle, and a session manager (WirePlumber) or patchbay GUI (Helvum / qpwgraph) connects them on the fly.

**NetworkWire** translates those exact primitives to `py-libp2p` (`main` / v0.8.0+):

| PipeWire / JACK Concept | NetworkWire Equivalent | `py-libp2p` Implementation | 
| ----- | ----- | ----- | 
| **Node** (Mic, Synth, App, Speaker) | Host, container, service, edge device, or virtual adapter | `libp2p.new_host(...)` with persistent `PeerID` via `FileSystemKeyStore` | 
| **Port** (Mono/Stereo In/Out, MIDI) | Typed network endpoint (`TCP`, `UDP`, `UNIX`, `TUN`, `NDJSON`, `RAW`) | Custom `TProtocol` handlers (`host.set_stream_handler`) & dialers (`host.new_stream`) | 
| **Link** (Patch Cable) | Active multiplexed bidirectional byte stream between two ports | `INetStream` over Yamux or QUIC, bridged inside a `trio.open_nursery()` | 
| **DSP / Effect Plugin** (EQ, Compressor) | Inline stream processor (rate limiter, tee/tap, fault injector, protocol adapter) | Middle-node `Host` reading from an `in` port, transforming bytes, and writing to an `out` port | 
| **Session Manager** (WirePlumber) | Policy engine & topology state synchronizer | **GossipSub** state mesh + `/networkwire/control/1.0.0` RPC protocol | 
| **Patchbay UI** (Helvum, qpwgraph) | Real-time node-graph canvas | Local WebSocket bridge serving live graph state to a node-editor frontend | 

## 2. System Architecture

NetworkWire is divided into three clean layers:

### Layer 1: Identity, Transport & Discovery (The "Hardware" Layer)

* **Persistent Node Identity:** Every NetworkWire daemon uses `libp2p.crypto.keystore.FileSystemKeyStore` so its `PeerID` remains stable across reboots. Saved wiring configurations ("patchbay scenes") remain valid over time.

* **Transports & Security:** Leverages `py-libp2p` transports (QUIC, TCP, WebSockets) with Noise/TLS encryption and Yamux/QUIC stream multiplexing so dozens of virtual links share a single underlying peer connection.

* **Discovery & NAT Traversal:**

  * **LAN:** mDNS for zero-configuration local peer discovery.

  * **WAN:** Kademlia DHT + configurable bootstrap peers.

  * **NAT:** AutoNAT + Circuit Relay v2 / DCUtR so nodes behind residential NAT or CGNAT can expose ports seamlessly.

### Layer 2: Control Plane & Graph State (The "WirePlumber" Layer)

* **Topology Broadcast (GossipSub):** All nodes subscribe to `/networkwire/topology/v1`. Whenever a node starts, stops, registers a local port, or establishes/tears down a link, it publishes a signed **Node Descriptor**:

  ```json
  {
    "peer_id": "12D3KooW...",
    "node_name": "edge-gateway-01",
    "timestamp": 1735855000,
    "ports": [
      {
        "port_id": "rtsp-cam-01",
        "direction": "out",
        "media_type": "tcp/stream",
        "binding": "127.0.0.1:8554",
        "tags": ["camera", "lab"]
      },
      {
        "port_id": "ssh-admin",
        "direction": "in",
        "media_type": "tcp/stream",
        "binding": "127.0.0.1:22",
        "tags": ["admin"]
      }
    ],
    "active_links": [
      {
        "link_id": "lnk-98a1",
        "src_peer": "12D3KooW...",
        "src_port": "rtsp-cam-01",
        "dst_peer": "12D3KooX...",
        "dst_port": "media-ingest"
      }
    ]
  }
  ```

* **Control Protocol (`/networkwire/control/1.0.0`):** A request/response RPC protocol used by the Session Manager (or CLI/GUI) to instruct nodes to mutate links without restarting processes:

  * `LINK(src_port, dst_peer_id, dst_port, link_id)`

  * `UNLINK(link_id)`

  * `INSPECT(link_id)` (returns byte counters, latency, and stream state)

* **Automated Session Rules:** A policy engine (equivalent to WirePlumber Lua scripts) can watch GossipSub advertisements and automatically wire matching ports (e.g., *"Automatically link any new port tagged `sensor-out` to `influx-bridge:ingest`"*).

### Layer 3: Stream Splicing & Inline Filters (The "DSP & Audio Engine" Layer)

* **Data Plane (`/networkwire/data/1.0.0`):**

  1. When `Node A` receives a `LINK` command, it dials `Node B` over `/networkwire/data/1.0.0`.

  2. `Node A` sends a lightweight handshake frame (`link_id`, `src_port`, `dst_port`, `media_type`).

  3. `Node B` validates port compatibility and binds the `INetStream` to its local endpoint (e.g., dials `127.0.0.1:22`).

  4. Both sides spawn bidirectional `trio` pump tasks (`stream.read()` $\leftrightarrow$ `local_socket`) inside a `trio.open_nursery()`.

* **Inline "DSP" Filter Nodes:**
  Because ports are uniform `INetStream` pipes, any node can act as an inline middleware block (`Source -> Filter -> Sink`):

  * **Tap / Tee Node:** Duplicates stream traffic to a local file/PCAP or secondary monitoring port.

  * **Shaper Node:** Injects artificial latency, jitter, packet loss, or bandwidth throttling for chaos testing.

  * **Framing / Protocol Adapter:** Wraps raw TCP bytes into length-prefixed frames or NDJSON records.

## 3. Application Interfaces & Port Drivers

To understand how real-world programs attach to NetworkWire, applications can be grouped by the local OS interface they expect. NetworkWire bridges these interfaces across peers using **four pluggable local port drivers**:

| Port Driver | Local OS Interface | Framing on `libp2p` Link | Example Applications | 
| ----- | ----- | ----- | ----- | 
| **`tcp-in` / `tcp-out`** | `127.0.0.1:<port>` TCP socket | Raw byte stream | `pi` coding agent $\leftrightarrow$ `llama.cpp`, SSH, Postgres, MCP servers | 
| **`udp-in` / `udp-out`** | `127.0.0.1:<port>` UDP socket | `[uint16 len][datagram]` (or QUIC datagrams) | `FFmpeg`, `GStreamer`, `MAVLink`, `OSC`, `dnsmasq`, LAN games | 
| **`stdio`** | Child process `stdin`/`stdout` | Raw or newline-delimited (NDJSON) | Local CLI tools, MCP `stdio` servers, `jq` / Python DSP filters | 
| **`tun` / `tap`** | Linux `/dev/net/tun` fd | `[uint16 len][IP / Ethernet frame]` | Web browsers, `ping`, Samba, multi-port / legacy apps | 

### 3.1 HTTP & TCP Stream Applications (`tcp-in` / `tcp-out`)

These applications expect a standard `localhost:<port>` TCP socket. NetworkWire acts as a local TCP listener on the client peer (`IN` port) and dials a local TCP server on the provider peer (`OUT` port), splicing bytes over a reliable `py-libp2p` stream:

* **AI Agents & Remote Inference (`pi` coding agent, OpenCode, Cline):**

  * **Interface:** `pi` (and similar agents) expects an OpenAI-compatible HTTP endpoint such as `http://127.0.0.1:8080/v1` or `http://127.0.0.1:1234/v1` configured via `models.json` or environment variables.

  * **Wiring:** On a GPU workstation, `llama-server`, `Ollama`, or `LM Studio` exposes a `tcp-out` port (`127.0.0.1:1234`). On a laptop, NetworkWire exposes a `tcp-in` port listening on `127.0.0.1:1234`. Patching them together lets `pi` talk to the remote GPU over LAN or WAN (via Circuit Relay / DCUtR) without TLS certificates or manual port forwarding.

  * **Inline DSP:** A token-counting or prompt-logging filter node can be wired mid-stream without modifying `pi` or `llama.cpp`.

* **MCP (Model Context Protocol) & Remote Tool Servers:**

  * **Interface:** Local HTTP/SSE (`http://127.0.0.1:3000/sse`) or `stdio` wrapped in a stream.

  * **Wiring:** An agent on Peer A connects to a database-query MCP server or browser-automation daemon running on Peer B.

* **Developer & Admin Tools (`ssh`, PostgreSQL/Redis clients, local web previews):**

  * **Interface:** Standard TCP sockets (`127.0.0.1:2222`, `127.0.0.1:5432`).

  * **Wiring:** Replaces ad-hoc `ssh -L` tunnels with persistent, visual links that survive IP changes because `py-libp2p` routes by `PeerID`.

### 3.2 UDP Datagram Applications (`udp-in` / `udp-out`)

Because `py-libp2p` streams (`INetStream`) are reliable, ordered byte streams while UDP is connectionless and message-framed, NetworkWire supports UDP applications in two modes:

1. **Length-Prefixed Framing over a Stream:** NetworkWire binds a local UDP socket (`127.0.0.1:<port>`), prepends a 2-byte length header (`[uint16 len][payload]`) to each datagram, writes it to the `libp2p` stream, and unframes it back into UDP datagrams on the remote peer. Ideal for DNS, control telemetry, and low-jitter messaging.

2. **Unreliable QUIC Datagrams:** Uses `libp2p`'s QUIC transport for low-latency media where dropped packets should not stall subsequent frames.

* **Real-Time Audio/Video Streaming (`FFmpeg`, `GStreamer`, `OBS Studio`):**

  * **Interface:** Sends/receives RTP, SRT, or MPEG-TS packets on `udp://127.0.0.1:5000`.

  * **Wiring:** Recreates PipeWire/JACK across hosts—an `FFmpeg` camera feed on a Raspberry Pi (`udp-out:5000`) patches into `OBS` or an AI vision pipeline on a workstation (`udp-in:5000`).

* **Local DNS & Service Discovery (`dnsmasq`, `CoreDNS`):**

  * **Interface:** Standard DNS queries on `127.0.0.1:53` (UDP).

  * **Wiring:** Patches a laptop's local DNS resolver port to a home Pi-hole or private split-horizon DNS peer.

* **IoT Telemetry, Robotics & Media Control (`MAVLink`, `StatsD`, `OSC`):**

  * **Interface:** Fire-and-forget UDP packets (e.g., `MAVLink` on `udp:14550` for drones, or Open Sound Control on `udp:9000`).

  * **Wiring:** A ground-control station (`QGroundControl`) patches into a drone companion computer's `MAVLink` UDP port, or an OSC controller patches into TouchDesigner/VCV Rack on another machine.

* **LAN Multiplayer Games (Minecraft, Valheim, Factorio):**

  * **Interface:** Game servers listening on a local UDP port (e.g., `udp:2456`).

  * **Wiring:** Peers patch their local `127.0.0.1:2456` UDP port directly to the host's game-server port without exposing public IP addresses.

### 3.3 Virtual Network Interfaces (`tun` / `tap`)

For applications that cannot be pointed at `127.0.0.1:<port>` (e.g., apps using hardcoded subnet IPs, dynamic port ranges like SIP/WebRTC, or raw ICMP `ping`), NetworkWire can expose a virtual NIC (`/dev/net/tun` for Layer-3 IP packets or `tap` for Layer-2 Ethernet frames), framing raw packets across a `py-libp2p` link for unmodified browsers, file shares (Samba), and network utilities.

## 4. Agent-Driven Orchestration

When NetworkWire's control plane is exposed directly to an AI agent, the agent acts as an autonomous **Session Manager** (an AI-driven WirePlumber)—dynamically discovering capabilities across the mesh, patching temporary links on demand, chaining multi-agent pipelines, and inserting inline inspection or guardrail filters.

### 4.1 Autonomous Agent Workflows

* **On-Demand Service & Database Discovery:**
  When a user asks *"Query the staging database on `workstation-02`,"* the agent queries the live GossipSub topology, locates `workstation-02`'s advertised `pg-staging` (`tcp-out`) port, allocates an ephemeral local `tcp-in` listener (`127.0.0.1:0`), patches them together, executes the query, and unlinks the circuit when finished.

* **Dynamic Hardware & Model Offloading:**
  A lightweight local agent on a laptop detects a heavy reasoning, vision, or transcription task, searches the mesh for peers advertising `media_type: openai-v1/70b` or `whisper-gpu`, temporarily patches a local HTTP port to that remote GPU peer, runs inference, and tears down the wire.

* **Multi-Agent Pipeline Patching:**
  A coordinator agent wires specialized agents running on separate machines into a live graph using `stdio` or HTTP ports (e.g., `Scraper Agent [ndjson-out] -> Summarizer Agent [ndjson-in/md-out] -> Publisher Agent [md-in]`), and can hot-swap middle agents mid-task without restarting upstream producers.

* **Inline "DSP" Debugging & Zero-Trust Sandboxing:**

  * **Live Diagnostics:** To debug a failing API integration, an agent splices an HTTP-tee / packet-inspector DSP node onto an active wire, captures headers for a few seconds, diagnoses the error, and removes the tap.

  * **Guardrail Enforcement:** Before granting an untrusted sub-agent access to a database or internal API, a supervising agent routes the link through a read-only SQL filter or rate-limiter node at the stream layer.

* **Ephemeral Zero-Config Sharing:**
  When an agent generates a local web dashboard, preview server, or simulation, it registers the local port as an `OUT` port on NetworkWire and patches it directly to the user's target device—bypassing NAT, firewalls, and manual reverse-proxy setup.

### 4.2 Agent Control Interfaces (`nwctl` & `nw-mcp`)

To make NetworkWire natively ergonomic for both bash-enabled coding agents (`pi`, OpenCode, Claude Code) and tool-calling runtimes, the local daemon exposes two thin control wrappers over its local IPC socket:

#### 1. Machine-Readable CLI (`nwctl --json`)

Designed for CLI-driven agents that inspect `--help` output and parse structured JSON responses:

* **Discover Mesh Peers & Ports:**

  ```bash
  nwctl peers --json
  ```

  Returns reachable nodes, RTT latency, and advertised ports (`port_id`, `direction`, `driver`, `media_type`, `tags`).

* **Create an Ephemeral or Persistent Link:**

  ```bash
  nwctl link workstation-02:pg-staging --local tcp:127.0.0.1:0 --json
  ```

  Allocates an ephemeral local port (`:0`), establishes the encrypted `py-libp2p` stream, and outputs:

  ```json
  {
    "link_id": "lnk-4f92c",
    "local_endpoint": "127.0.0.1:54321",
    "remote_peer": "12D3KooW...",
    "remote_port": "pg-staging",
    "status": "connected"
  }
  ```

* **Expose a Local Service to the Mesh:**

  ```bash
  nwctl expose --name dev-dashboard --driver tcp-out --target 127.0.0.1:8000 --media http --json
  ```

* **Insert an Inline DSP Filter / Tap:**

  ```bash
  nwctl tap lnk-4f92c --filter http-inspect --duration 10s --json
  ```

* **Tear Down a Link:**

  ```bash
  nwctl unlink lnk-4f92c --json
  ```

#### 2. Model Context Protocol Server (`nw-mcp`)

A lightweight local MCP server (`stdio` or SSE) that exposes NetworkWire graph operations as typed MCP tools and emits resource/tool notifications whenever peers join or leave the GossipSub mesh:

| MCP Tool / Resource | Parameters | Description | 
| ----- | ----- | ----- | 
| `nw://topology` *(Resource)* | — | Live JSON snapshot of all known mesh peers, advertised ports, and active links. | 
| `list_mesh_ports` | `media_type?`, `tag?`, `direction?` | Queries GossipSub state to find matching ports across LAN/WAN peers. | 
| `create_wire` | `remote_peer`, `remote_port`, `driver`, `local_bind?` | Opens a local `IN` port (defaulting to `127.0.0.1:0`) and patches it to the remote `OUT` port, returning the local endpoint and `link_id`. | 
| `expose_local_port` | `port_id`, `driver`, `target_addr`, `media_type` | Registers a local socket or `stdio` process as an advertised port on the mesh. | 
| `insert_filter` | `link_id`, `filter_type`, `config?`, `ttl_sec?` | Splices an inline DSP filter node (e.g., `tap`, `rate-limit`, `sql-readonly`) into an active wire. | 
| `remove_wire` | `link_id` | Closes the underlying `libp2p` stream and releases any ephemeral local sockets. | 

## 5. Embeddable Python Library (`networkwire` SDK)

Beyond operating as an external background daemon, NetworkWire can be imported directly into Python applications (`pip install networkwire`) as an **in-process patchable network layer**. Instead of hardcoding IP addresses, HTTP URLs, or message brokers, developers register typed **Input/Output Ports** on a `WireNode` and read/write streams natively—leaving peer discovery, NAT traversal, encryption, and runtime topology rewiring completely decoupled from business logic.

### 5.1 Core `WireNode` SDK (`trio`-Native)

Built directly on `py-libp2p`'s `trio` runtime, `WireNode` eliminates localhost TCP/UDP proxy overhead by exposing native async stream channels (`InputPort` and `OutputPort`) that automatically appear on the GossipSub patchbay graph:

```python
import trio
from networkwire import WireNode

async def run_worker():
    # Automatically manages FileSystemKeyStore identity, mDNS/DHT, and NAT relay
    async with WireNode(name="vision-worker", key_dir="./keys") as node:
        # 1. Declare typed ports (advertised on the mesh patchbay)
        frames_in = node.add_input("frames", media="video/h264")
        events_out = node.add_output("detections", media="application/json")

        # 2. Pure business logic—agnostic to peer addresses or transport
        async for stream in frames_in.connections():
            async for frame in stream.iter_frames():
                result = detect_objects(frame)
                # Automatically multiplexes to all downstream linked peers
                await events_out.broadcast_json(result)

trio.run(run_worker)
```

#### Key Library Capabilities

* **Zero-Code Topology Shifts & Fan-Out:** Whether `frames` is fed by a local camera script over mDNS, a remote drone over WAN Circuit Relay, or a replayed test fixture, application code remains unchanged. Linking `events_out` to multiple downstream consumers automatically fans out streams across multiplexed `INetStream` channels.

* **Live Middleware & Hot-Swapping:** Operators or AI agents can splice rate-limiters, schema validators, or telemetry taps between running Python services without restarting processes.

* **In-Memory Unit Testing:** Developers can wire a `MockProducerPort` directly into an `InputPort` during tests without spinning up sockets or containers.

* **Hybrid Control Socket:** An embedded `WireNode` can optionally expose the local `nwctl` / `nw-mcp` IPC socket so external CLI tools and agents can inspect and rewire its internal ports at runtime.

### 5.2 Pluggable `httpx` Transport Adapter (`nw://` URLs)

For applications using standard HTTP client libraries (`httpx`, `openai`, `anthropic`), `networkwire` provides a custom `AsyncBaseTransport` (`NetworkWireTransport`) that intercepts `nw://<peer-name-or-id>/<port_id>/...` URLs and routes HTTP requests directly over a multiplexed `py-libp2p` stream without binding local OS ports:

```python
import httpx
from networkwire import WireNode
from networkwire.http import NetworkWireTransport

async def query_remote_llm(node: WireNode):
    transport = NetworkWireTransport(node)
    async with httpx.AsyncClient(transport=transport) as client:
        # Routes directly to peer "gpu-rig-01", port "llama-api" over encrypted libp2p
        resp = await client.post(
            "http://gpu-rig-01.llama-api.nw/v1/chat/completions",
            json={"model": "qwen-2.5-coder", "messages": [{"role": "user", "content": "Hello"}]}
        )
        return resp.json()
```

### 5.3 `asyncio` Compatibility Bridge (`AsyncioWireNode`)

Because `py-libp2p` (v0.8.0+) standardized exclusively on `trio` while much of the Python web and AI ecosystem (`FastAPI`, `openai`, `mcp`) runs on `asyncio`, the SDK includes an `AsyncioWireNode` wrapper. It executes the core `trio` `WireNode` inside a dedicated background worker thread (or via `trio-asyncio`) and bridges stream reads/writes through thread-safe async queues—allowing `asyncio` applications to `await node.open_stream(...)` without altering their event loop.

## 6. Technical Constraints & Design Decisions (`py-libp2p` `main`)

1. **`trio` Concurrency Runtime:**
   Current `py-libp2p` (`main` / v0.8.0+) uses **`trio`** exclusively (having dropped `asyncio`). All NetworkWire core daemons, socket bridges, and stream pumps must be implemented using `trio` structured concurrency (`trio.open_nursery()`, `trio.open_tcp_stream()`, `trio.MemoryReceiveChannel`), with `asyncio` interoperability handled at the library boundary via `AsyncioWireNode`.

2. **Performance Profile & Ideal Use Cases:**
   Because framing, multiplexing, and encryption run in Python user space, NetworkWire is optimized for **control-plane flexibility, edge/IoT orchestration, service tunneling, AI agent/tool chaining, and dynamic network labs** rather than multi-gigabit raw L2 packet switching.

3. **Port Type Safety:**
   Just as PipeWire prevents wiring a MIDI port directly into a raw audio speaker without a synthesizer node in between, NetworkWire enforces `media_type` compatibility on `LINK` requests unless an explicit adapter/filter node is placed inline.

## 7. Development Roadmap

### Phase 1: Core SDK, Daemon & Two-Node Stream Patcher (MVP)

* [ ] Initialize `py-libp2p` host wrapper (`WireNode`) with `FileSystemKeyStore` and `trio` lifecycle management.

* [ ] Implement native `InputPort` / `OutputPort` stream abstractions alongside OS port drivers (`tcp-in`/`tcp-out` and length-prefixed `udp-in`/`udp-out`).

* [ ] Implement `/networkwire/data/1.0.0` stream handshake and bidirectional `trio` byte-pump splicing.

* [ ] Implement `/networkwire/control/1.0.0` RPC (`LINK`, `UNLINK`, `LIST_PORTS`) + the `nwctl --json` CLI.

### Phase 2: Decentralized Topology, Auto-Wiring & Library Adapters

* [ ] Integrate mDNS (local) and Kademlia DHT (WAN) peer discovery.

* [ ] Implement GossipSub `/networkwire/topology/v1` state broadcasting and local graph cache.

* [ ] Build a rule-based Session Manager daemon supporting declarative auto-connect rules (YAML/TOML).

* [ ] Ship the `nw-mcp` server (`stdio`/SSE), `NetworkWireTransport` (`httpx` adapter), and `AsyncioWireNode` bridge.

### Phase 3: Inline DSP Filters & Visual Patchbay

* [ ] Create a `FilterNode` SDK (`in_port` $\rightarrow$ `async def process(chunk)` $\rightarrow$ `out_port`) with built-in Tap, Throttle, and Chaos filters.

* [ ] Expose a local WebSocket API mirroring the GossipSub topology graph.

* [ ] Build a browser-based patchbay UI (React Flow / LiteGraph) for drag-and-drop live network wiring.

---

## Appendix: Concept Evolution & Q&A Recap

This appendix preserves the original design questions that shaped **NetworkWire**, paired with concise recaps of the answers and cross-references to the full architectural specifications above.

### Q1: Applying the PipeWire / JACK Patchbay Paradigm to Networking
> **Question:** *"Do you know PipeWire multimedia server or JACK where you can create new connections between devices? What if someone wants to implement a similar concept but in networking?"*

* **Answer Recap:** Yes—PipeWire and JACK expose media sources/sinks as **nodes** with typed **ports**, allowing a session manager (WirePlumber) or patchbay GUI (Helvum, `qpwgraph`) to dynamically wire **links** and inline DSP plugins in real time. Applied to networking, this shifts routing from static firewall/VPN configurations to a live node-graph where services, virtual interfaces (`veth`, `tun`/`tap`), and inline packet filters (rate limiters, taps, proxies) can be patched together dynamically. While SDN controllers, service meshes (Cilium), and overlay VPNs (Tailscale) implement parts of this model, a dedicated network patchbay treats every endpoint and middleware processor as first-class composable graph nodes.
* **See Also:** [Section 1: Core Metaphor & Domain Mapping](#1-core-metaphor--domain-mapping)

### Q2: Architecting the Concept on `py-libp2p` (`main`)
> **Question:** *"I was thinking to use `py-libp2p` (look at current `main` GitHub)—can you sketch a plan for that?"*

* **Answer Recap:** `py-libp2p` (`main` / v0.8.0+) maps directly to PipeWire primitives: a `Host` with `FileSystemKeyStore` serves as a persistent **Node**; custom `TProtocol` handlers/dialers act as typed **Ports**; multiplexed `INetStream` channels over Yamux or QUIC act as **Links**; and **GossipSub** paired with a `/networkwire/control/1.0.0` RPC protocol forms a decentralized **WirePlumber** control plane with mDNS/DHT discovery and Circuit Relay v2 / DCUtR NAT traversal. Because current `py-libp2p` standardized exclusively on **`trio`**, all stream splicing and control loops should be built with `trio` structured concurrency.
* **See Also:** [Section 1: Core Metaphor & Domain Mapping](#1-core-metaphor--domain-mapping), [Section 2: System Architecture](#2-system-architecture), [Section 6: Technical Constraints & Design Decisions](#6-technical-constraints--design-decisions-py-libp2p-main), and [Section 7: Development Roadmap](#7-development-roadmap)

### Q3: Concrete Application Examples Across HTTP/TCP, UDP, and Virtual Interfaces
> **Question:** *"I need examples of apps that can use this—like `pi` agent or similar that can connect to an inference engine running on another peer (local or WAN) over HTTP. What about UDP? What programs can you suggest could use such a tool so I can understand interfaces to various apps using the service?"*

* **Answer Recap:** Applications attach to NetworkWire through four local OS port drivers:
  1. **HTTP / TCP (`tcp-in` / `tcp-out`):** Coding agents (`pi`, OpenCode, Cline) connect to `http://127.0.0.1:<port>/v1` and get patched directly to a remote `llama.cpp`, `Ollama`, or `LM Studio` inference server over LAN/WAN without TLS setup or port forwarding; similarly used for MCP servers, SSH, and databases.
  2. **UDP (`udp-in` / `udp-out`):** Datagrams are wrapped in 2-byte length-prefixed frames over reliable `libp2p` streams (or sent via QUIC datagrams) to support live media streaming (`FFmpeg`, `GStreamer`, `OBS`), local DNS (`dnsmasq`), drone/synth telemetry (`MAVLink`, `OSC`), and LAN multiplayer games.
  3. **Process I/O (`stdio`):** Pipes `stdin`/`stdout` for local CLI tools, MCP `stdio` servers, and inline filter scripts.
  4. **Virtual NICs (`tun` / `tap`):** Bridges raw Layer-3 IP packets or Layer-2 Ethernet frames for unmodified browsers, `ping`, or Samba file shares.
* **See Also:** [Section 3: Application Interfaces & Port Drivers](#3-application-interfaces--port-drivers)

### Q4: Autonomous Usage by AI Agents & Agent-Facing Control Interfaces
> **Question:** *"Suppose this project would be used by an agent itself for answering user questions like 'I need to connect to a database on PC xxx'—what interface should it expose? In general, how could NetworkWire be used by agents themselves?"*

* **Answer Recap:** Exposing NetworkWire's control plane turns an AI agent into an autonomous **Session Manager** capable of discovering peer services on GossipSub, provisioning ephemeral `127.0.0.1:0` local ports on demand, offloading heavy inference to GPU peers, chaining multi-agent pipelines, and splicing inline "DSP" inspection or read-only guardrail filters onto active links. To support both bash-enabled coding agents and tool-calling runtimes, NetworkWire exposes two thin wrappers: a machine-readable CLI (**`nwctl --json`**) and a local Model Context Protocol server (**`nw-mcp`**).
* **See Also:** [Section 4: Agent-Driven Orchestration](#4-agent-driven-orchestration)

### Q5: Using NetworkWire as an Embeddable Python Library
> **Question:** *"Another idea: what happens if a developer wants to use NetworkWire as a Python library to use it as a network layer for their app, to give flexibility?"*

* **Answer Recap:** Packaging NetworkWire as an importable SDK (`pip install networkwire`) provides an in-process, patchable network layer via **`WireNode`**, allowing Python developers to declare typed `InputPort` and `OutputPort` channels without hardcoding peer addresses, brokers, or TLS configs—while retaining live runtime rewiring, automatic stream fan-out, and in-memory unit testing. For existing HTTP/AI ecosystems, the SDK includes **`NetworkWireTransport`** (an `httpx.AsyncBaseTransport` routing `*.nw` URLs directly over `libp2p` streams) and **`AsyncioWireNode`** (bridging `py-libp2p`'s `trio` core to `asyncio` frameworks like `FastAPI` and `openai`).
* **See Also:** [Section 5: Embeddable Python Library (`networkwire` SDK)](#5-embeddable-python-library-networkwire-sdk)