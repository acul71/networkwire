#!/usr/bin/env bash
# Demo 05: UDP datagram round-trip through udp-out splice.
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "05-udp-echo"

UDP_ECHO_PORT="$(free_port)"
IPC_A="$RUN_TMP/nw-a.sock"
IPC_B="$RUN_TMP/nw-b.sock"

"$PY" - <<PY >"$LOG_DIR/udp-echo.log" 2>&1 &
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind(("127.0.0.1", $UDP_ECHO_PORT))
while True:
    data, addr = s.recvfrom(65535)
    s.sendto(data, addr)
PY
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

nw "$IPC_B" expose --name udp-echo --driver udp-out --target "127.0.0.1:${UDP_ECHO_PORT}" --json >"$LOG_DIR/expose.json"
nw "$IPC_A" dial "$ADDR_B" --json >"$LOG_DIR/dial.json"

LINK_JSON="$(nw "$IPC_A" link "${PEER_B}:udp-echo" --local udp:127.0.0.1:0 --json)"
printf '%s\n' "$LINK_JSON" >"$LOG_DIR/link.json"
echo "link: $LINK_JSON"
LOCAL="$(json_get "$LINK_JSON" 'd["local_endpoint"]')"
LOCAL_HOST="${LOCAL%:*}"
LOCAL_PORT="${LOCAL##*:}"

PAYLOAD="nw-udp-demo-$$"
set +e
GOT="$("$PY" - <<PY
import socket, time
msg = b"$PAYLOAD"
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(3.0)
# give udp link stream time to come up
time.sleep(0.4)
s.sendto(msg, ("$LOCAL_HOST", int("$LOCAL_PORT")))
data, _ = s.recvfrom(65535)
print(data.decode())
PY
)"
UDP_RC=$?
set -e
echo "udp_echo_got=${GOT:-}"
printf '%s\n' "${GOT:-}" >"$LOG_DIR/udp-response.txt"

RESULT=FAIL
[[ "$UDP_RC" -eq 0 && "$GOT" == "$PAYLOAD" ]] && RESULT=PASS
write_result \
  "result: $RESULT" \
  "payload: $PAYLOAD" \
  "echoed: ${GOT:-}" \
  "local_udp: $LOCAL" \
  "peer_b: $PEER_B" \
  "claim: UDP datagram round-trips through udp-out length-prefixed splice"

[[ "$RESULT" == "PASS" ]] || { cat "$LOG_DIR"/peer-*.log; exit 1; }
echo "OK — proof in $LOG_DIR"
