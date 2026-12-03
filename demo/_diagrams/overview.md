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
```
