```mermaid
sequenceDiagram
  participant FF as ffmpeg (PC_1)
  participant A as peer-a
  participant B as peer-b
  participant S as UDP null sink
  B->>S: udp-out expose
  A->>B: dial + link udp:
  FF->>A: MPEG-TS/UDP 1s sine
  A->>B: framed datagrams
  B->>S: packet count ≥ 1
```
