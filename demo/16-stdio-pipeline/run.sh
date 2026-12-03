#!/usr/bin/env bash
# Demo 16: stdio-out process pipeline (uppercase filter on PC_2).
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "16-stdio-pipeline"

IPC_A="$RUN_TMP/nw-a.sock"
IPC_B="$RUN_TMP/nw-b.sock"
UPPER="$DEMO_DIR/upper.py"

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

# JSON argv list so spaces in path are safe
TARGET="$("$PY" -c 'import json,sys; print(json.dumps([sys.executable,"-u",sys.argv[1]]))' "$UPPER")"
nw "$IPC_B" expose --name upper --driver stdio-out --target "$TARGET" --json >"$LOG_DIR/expose.json"
nw "$IPC_A" dial "$ADDR_B" --json >"$LOG_DIR/dial.json"
sleep 0.4

LINK_JSON="$(nw "$IPC_A" link "${PEER_B}:upper" --local tcp:127.0.0.1:0 --json)"
printf '%s\n' "$LINK_JSON" >"$LOG_DIR/link.json"
LOCAL="$(json_get "$LINK_JSON" 'd["local_endpoint"]')"
LOCAL_HOST="${LOCAL%:*}"
LOCAL_PORT="${LOCAL##*:}"

PAYLOAD="hello stdio"
GOT="$("$PY" - <<PY
import socket, time
s = socket.create_connection(("$LOCAL_HOST", int("$LOCAL_PORT")), timeout=3)
time.sleep(0.3)
s.sendall(b"$PAYLOAD\n")
s.settimeout(3.0)
buf = b""
while b"\n" not in buf:
    chunk = s.recv(4096)
    if not chunk:
        break
    buf += chunk
print(buf.decode().strip())
s.close()
PY
)"
printf '%s\n' "$GOT" >"$LOG_DIR/response.txt"
echo "got=$GOT"

RESULT=FAIL
[[ "$GOT" == "HELLO STDIO" ]] && RESULT=PASS
write_result \
  "result: $RESULT" \
  "sent: $PAYLOAD" \
  "got: $GOT" \
  "claim: stdio-out uppercase process on PC_2 transforms bytes through TCP link"

[[ "$RESULT" == "PASS" ]] || { cat "$LOG_DIR"/peer-*.log; exit 1; }
echo "OK — proof in $LOG_DIR"
