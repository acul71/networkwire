# NetworkWire demos

Hands-on scenarios under `demo/<nn>-<name>/`. Each demo has its own `README.md` and a `run.sh` that writes a timestamped proof log under `logs/`.

Shared helpers: [`_lib.sh`](_lib.sh).

## Visual sketches

Open the interactive board (peer boxes `PC_1` / `PC_2`, port tags, living wires):

**[sketches.html](sketches.html)** — open in a browser (`xdg-open demo/sketches.html`).

README Mermaid blocks stay as optional **protocol timelines**; the HTML page is the machine-and-port overview.

Each demo README may also open with a Mermaid **Sketch**. Canonical Mermaid sources live in [`_diagrams/`](_diagrams/). **Edit `_diagrams/` first**, then mirror into the demo `README.md` — GitHub cannot import fragments.

## Suite overview

Per-demo sketches use **`sequenceDiagram` timelines** (order of operations). The suite path below is the suggested run order only — not a traffic topology.

```mermaid
flowchart LR
  d01["01 two-peer link"] --> d02["02 find-ports"]
  d02 --> d03["03 relay circuit"]
  d03 --> d04["04 scenes"]
  d04 --> d05["05 UDP echo"]
  d05 --> d06["06 TUN ping"]
  d06 --> d07["07 SDK embed"]
  d07 --> d08["08 filters tap"]
  d08 --> d09["09 UI topology"]
  d09 --> d10["10 authz ACL"]
  d10 --> d11["11 graph UI"]
  d11 --> d12["12 DNS UDP"]
  d12 --> d13["13 FFmpeg UDP"]
  d13 --> d14["14 MCP tools"]
  d14 --> d15["15 httpx nw"]
  d15 --> d16["16 stdio pipeline"]
  d16 --> d17["17 max-bytes"]
  d17 --> d18["18 room hub chat"]
  d18 --> d19["19 room hub media"]
```

Source: [`_diagrams/overview.md`](_diagrams/overview.md).

## Diagrams

| Demo | Fragment | Also in README |
|---|---|---|
| Suite path (01→19) | [`_diagrams/overview.md`](_diagrams/overview.md) | above |
| 01 | [`_diagrams/01-two-peer-link.md`](_diagrams/01-two-peer-link.md) | [01-two-peer-link](01-two-peer-link/) |
| 02 | [`_diagrams/02-discovery-find-ports.md`](_diagrams/02-discovery-find-ports.md) | [02-discovery-find-ports](02-discovery-find-ports/) |
| 03 | [`_diagrams/03-relay-circuit.md`](_diagrams/03-relay-circuit.md) | [03-relay-circuit](03-relay-circuit/) |
| 04 | [`_diagrams/04-scenes.md`](_diagrams/04-scenes.md) | [04-scenes](04-scenes/) |
| 05 | [`_diagrams/05-udp-echo.md`](_diagrams/05-udp-echo.md) | [05-udp-echo](05-udp-echo/) |
| 06 | [`_diagrams/06-tun-ping.md`](_diagrams/06-tun-ping.md) | [06-tun-ping](06-tun-ping/) |
| 07 | [`_diagrams/07-sdk-embed.md`](_diagrams/07-sdk-embed.md) | [07-sdk-embed](07-sdk-embed/) |
| 08 | [`_diagrams/08-filters-tap.md`](_diagrams/08-filters-tap.md) | [08-filters-tap](08-filters-tap/) |
| 09 | [`_diagrams/09-ui-topology.md`](_diagrams/09-ui-topology.md) | [09-ui-topology](09-ui-topology/) |
| 10 | [`_diagrams/10-authz-acl.md`](_diagrams/10-authz-acl.md) | [10-authz-acl](10-authz-acl/) |
| 11 | [`_diagrams/11-graph-ui.md`](_diagrams/11-graph-ui.md) | [11-graph-ui](11-graph-ui/) |
| 12 | [`_diagrams/12-dns-udp.md`](_diagrams/12-dns-udp.md) | [12-dns-udp](12-dns-udp/) |
| 13 | [`_diagrams/13-rtp-ffmpeg.md`](_diagrams/13-rtp-ffmpeg.md) | [13-rtp-ffmpeg](13-rtp-ffmpeg/) |
| 14 | [`_diagrams/14-mcp-tools.md`](_diagrams/14-mcp-tools.md) | [14-mcp-tools](14-mcp-tools/) |
| 15 | [`_diagrams/15-httpx-nw.md`](_diagrams/15-httpx-nw.md) | [15-httpx-nw](15-httpx-nw/) |
| 16 | [`_diagrams/16-stdio-pipeline.md`](_diagrams/16-stdio-pipeline.md) | [16-stdio-pipeline](16-stdio-pipeline/) |
| 17 | [`_diagrams/17-max-bytes.md`](_diagrams/17-max-bytes.md) | [17-max-bytes](17-max-bytes/) |
| 18 | [`_diagrams/18-room-hub-chat.md`](_diagrams/18-room-hub-chat.md) | [18-room-hub-chat](18-room-hub-chat/) |
| 19 | [`_diagrams/19-room-hub-media.md`](_diagrams/19-room-hub-media.md) | [19-room-hub-media](19-room-hub-media/) |

## Layout

```text
demo/
  README.md
  sketches.html          Peer-box sketch board (open in browser)
  _diagrams/             Mermaid sources (mirror into demo READMEs)
  _lib.sh
  01-two-peer-link/          SP1 TCP splice
  02-discovery-find-ports/   SP2 GossipSub find-ports
  03-relay-circuit/          SP2 Circuit Relay v2
  04-scenes/                 SP3 scene save/load
  05-udp-echo/               SP4 UDP datagram round-trip
  06-tun-ping/               SP5 TUN (or SKIP)
  07-sdk-embed/              SP6 EmbeddableNode / asyncio bridge
  08-filters-tap/            SP7 tap filter
  09-ui-topology/            SP8 HTTP UI + /api/topology
  10-authz-acl/              SP9 ACL + audit + sign
  11-graph-ui/               SP8+ WS/SVG patchbay
  12-dns-udp/                SP4+ DNS through UDP splice
  13-rtp-ffmpeg/             SP4+ FFmpeg MPEG-TS/UDP (or SKIP)
  14-mcp-tools/              SP10 nw-mcp stdio tools
  15-httpx-nw/               SP6+ httpx nw:// transport
  16-stdio-pipeline/         stdio-out process splice
  17-max-bytes/              SP7+ max-bytes guardrail
  18-room-hub-chat/          N→1 chat room (10 clients + hub)
  19-room-hub-media/         N→1 SFU-shaped frame hub
```

## Conventions

| Item | Rule |
|---|---|
| Runner | `./demo/<name>/run.sh` from repo root |
| Logs | `logs/<UTC-timestamp>/` — `RESULT.txt`, daemon logs, JSON snapshots |
| Exit `0` | Claim proved (`PASS`) or documented `SKIP` (`ALLOW_SKIP=1` for TUN/FFmpeg) |
| Python | Repo `.venv` (`uv sync` first) |
| Hold UI | `KEEP=1` where noted |

## Index

| Dir | SP | What it proves |
|---|---|---|
| [01-two-peer-link](01-two-peer-link/) | SP1 | dial → expose → TCP link → HTTP 200 |
| [02-discovery-find-ports](02-discovery-find-ports/) | SP2 | `find-ports` sees remote name + HTTP 200 |
| [03-relay-circuit](03-relay-circuit/) | SP2 | reserve + dial-via-relay → HTTP 200 |
| [04-scenes](04-scenes/) | SP3 | scene-save/load restores exposes |
| [05-udp-echo](05-udp-echo/) | SP4 | UDP payload round-trip via `udp-out` |
| [06-tun-ping](06-tun-ping/) | SP5 | TUN open / expose (or `SKIP`) |
| [07-sdk-embed](07-sdk-embed/) | SP6 | EmbeddableNode + asyncio bridge |
| [08-filters-tap](08-filters-tap/) | SP7 | tap file non-empty + HTTP 200 |
| [09-ui-topology](09-ui-topology/) | SP8 | UI HTML + topology API lists peer |
| [10-authz-acl](10-authz-acl/) | SP9 | ACL deny/allow + audit + sign/verify |
| [11-graph-ui](11-graph-ui/) | SP8+ | patchbay assets + WS/HTTP topology |
| [12-dns-udp](12-dns-udp/) | SP4+ | DNS A query through UDP splice |
| [13-rtp-ffmpeg](13-rtp-ffmpeg/) | SP4+ | FFmpeg MPEG-TS/UDP packets (or `SKIP`) |
| [14-mcp-tools](14-mcp-tools/) | SP10 | nw-mcp list_mesh_ports + create_wire |
| [15-httpx-nw](15-httpx-nw/) | SP6+ | httpx `nw://mesh/…` → HTTP 200 |
| [16-stdio-pipeline](16-stdio-pipeline/) | — | stdio-out uppercase process |
| [17-max-bytes](17-max-bytes/) | SP7+ | max-bytes filter audit trip |
| [18-room-hub-chat](18-room-hub-chat/) | — | 10 clients → one chat hub; app fan-out |
| [19-room-hub-media](19-room-hub-media/) | — | 10 clients → one frame hub (SFU-shaped) |

## Run all

```bash
uv sync
for d in demo/0{1..9}-*/ demo/1{0..9}-*/; do
  echo ">>> $d"
  if [[ "$d" == *06-tun* || "$d" == *13-rtp* ]]; then ALLOW_SKIP=1 "$d/run.sh"; else "$d/run.sh"; fi
done
```

