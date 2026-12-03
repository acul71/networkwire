# Demo 15 — httpx `nw://` transport

`NetworkWireTransport` auto-links via IPC and GETs the remote exposed HTTP port.

URL form: `nw://mesh/<peer_id>/<port_id>/path` (mount `nw://` on the client; PeerID is in the path because httpx lowercases hosts).

## Run

```bash
./demo/15-httpx-nw/run.sh
```

Honesty: uses ephemeral local bind through the daemon (same path as `nwctl link`), not an in-process libp2p stack.
