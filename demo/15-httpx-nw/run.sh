#!/usr/bin/env bash
# Demo 15: httpx NetworkWireTransport nw://peer/port → HTTP 200.
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "15-httpx-nw"

HTTP_PORT="$(free_port)"
IPC_A="$RUN_TMP/nw-a.sock"
IPC_B="$RUN_TMP/nw-b.sock"

"$PY" -m http.server "$HTTP_PORT" --bind 127.0.0.1 >"$LOG_DIR/http-server.log" 2>&1 &
sleep 0.2

"$PY" -m networkwire.daemon --ipc "$IPC_A" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$RUN_TMP/ka" --node-name peer-a --connect-mode manual --no-mdns \
  >"$LOG_DIR/peer-a.log" 2>&1 &
PID_A=$!
"$PY" -m networkwire.daemon --ipc "$IPC_B" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$RUN_TMP/kb" --node-name peer-b --connect-mode manual --no-mdns \
  >"$LOG_DIR/peer-b.log" 2>&1 &
PID_B=$!
if ! wait_ipc "$IPC_A" "$IPC_B" -- "$PID_A" "$PID_B"; then cat "$LOG_DIR"/peer-*.log; exit 1; fi
sleep 0.2

INFO_B="$(nw "$IPC_B" info --json)"
PEER_B="$(json_get "$INFO_B" 'd["peer_id"]')"
ADDR_B="$(json_get "$INFO_B" 'd["listen_addrs"][0]')"

nw "$IPC_B" expose --name echo-http --driver tcp-out --target "127.0.0.1:${HTTP_PORT}" --json >"$LOG_DIR/expose.json"
nw "$IPC_A" dial "$ADDR_B" --json >"$LOG_DIR/dial.json"
sleep 0.4

"$PY" - <<PY >"$LOG_DIR/httpx.json"
import asyncio, json
from pathlib import Path
import httpx
from networkwire.http import NetworkWireTransport

async def main():
    transport = NetworkWireTransport(Path("$IPC_A"))
    async with httpx.AsyncClient(mounts={"nw://": transport}) as client:
        # PeerID in path (host is dummy — httpx lowercases hosts)
        r = await client.get("nw://mesh/$PEER_B/echo-http/")
        out = {"status_code": r.status_code, "body_len": len(r.content)}
    await transport.aclose()
    print(json.dumps(out))

asyncio.run(main())
PY

STATUS="$(json_get "$(cat "$LOG_DIR/httpx.json")" 'd["status_code"]')"
echo "http_status=$STATUS"

RESULT=FAIL
[[ "$STATUS" == "200" ]] && RESULT=PASS
write_result \
  "result: $RESULT" \
  "http_status: $STATUS" \
  "claim: httpx NetworkWireTransport GET nw://peer/echo-http/ returns 200"

[[ "$RESULT" == "PASS" ]] || { cat "$LOG_DIR"/peer-*.log; exit 1; }
echo "OK — proof in $LOG_DIR"
