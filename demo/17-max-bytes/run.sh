#!/usr/bin/env bash
# Demo 17: max-bytes filter stops forwarding after N bytes.
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "17-max-bytes"

HTTP_PORT="$(free_port)"
IPC_A="$RUN_TMP/nw-a.sock"
IPC_B="$RUN_TMP/nw-b.sock"

# Slow-ish echo that accepts POST body and reflects it
"$PY" - <<PY >"$LOG_DIR/http-echo.log" 2>&1 &
from http.server import BaseHTTPRequestHandler, HTTPServer

class H(BaseHTTPRequestHandler):
    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(n)
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a):
        pass

HTTPServer(("127.0.0.1", $HTTP_PORT), H).serve_forever()
PY
sleep 0.3

"$PY" -m networkwire.daemon --ipc "$IPC_A" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$RUN_TMP/ka" --node-name peer-a --connect-mode manual --no-mdns \
  --audit-log "$LOG_DIR/audit-a.jsonl" \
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
LINK_JSON="$(nw "$IPC_A" link "${PEER_B}:echo-http" --local tcp:127.0.0.1:0 --json)"
printf '%s\n' "$LINK_JSON" >"$LOG_DIR/link.json"
LINK_ID="$(json_get "$LINK_JSON" 'd["link_id"]')"
LOCAL="$(json_get "$LINK_JSON" 'd["local_endpoint"]')"
LOCAL_HOST="${LOCAL%:*}"
LOCAL_PORT="${LOCAL##*:}"

nw "$IPC_A" tap "$LINK_ID" --filter max-bytes --max-bytes 32 --json >"$LOG_DIR/tap.json"
sleep 0.3

# Send 200 bytes — filter should trip; transfer incomplete or short
"$PY" - <<PY >"$LOG_DIR/client.json"
import json, socket, time
payload = b"A" * 200
req = (
    b"POST / HTTP/1.1\r\nHost: x\r\nContent-Length: 200\r\nConnection: close\r\n\r\n"
    + payload
)
s = socket.create_connection(("$LOCAL_HOST", int("$LOCAL_PORT")), timeout=3)
time.sleep(0.2)
s.sendall(req)
s.settimeout(2.0)
buf = b""
try:
    while True:
        chunk = s.recv(4096)
        if not chunk:
            break
        buf += chunk
except socket.timeout:
    pass
s.close()
print(json.dumps({"recv_len": len(buf), "has_body_marker": b"\r\n\r\n" in buf}))
PY

RECV="$(json_get "$(cat "$LOG_DIR/client.json")" 'd["recv_len"]')"
# Audit should mention filter_max_bytes
AUDIT_HIT=False
if [[ -f "$LOG_DIR/audit-a.jsonl" ]] && grep -q filter_max_bytes "$LOG_DIR/audit-a.jsonl"; then
  AUDIT_HIT=True
fi
echo "recv_len=$RECV audit=$AUDIT_HIT"

# Pass if audit tripped OR response clearly truncated vs full 200-byte echo
RESULT=FAIL
if [[ "$AUDIT_HIT" == "True" ]]; then
  RESULT=PASS
elif [[ "${RECV:-0}" -lt 180 ]]; then
  # incomplete HTTP response under cap pressure
  RESULT=PASS
fi

write_result \
  "result: $RESULT" \
  "recv_len: $RECV" \
  "audit_max_bytes: $AUDIT_HIT" \
  "claim: max-bytes filter trips (audit) and/or truncates oversized transfer"

[[ "$RESULT" == "PASS" ]] || { cat "$LOG_DIR"/peer-*.log "$LOG_DIR/audit-a.jsonl" 2>/dev/null; exit 1; }
echo "OK — proof in $LOG_DIR"
