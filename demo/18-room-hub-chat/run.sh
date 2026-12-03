#!/usr/bin/env bash
# Demo 18: N clients → one room-chat hub (default CLIENTS=10).
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "18-room-hub-chat"

CLIENTS="${CLIENTS:-10}"
CHAT_PORT="$(free_port)"
IPC_HUB="$RUN_TMP/nw-hub.sock"

"$PY" "$DEMO_DIR/room_server.py" 127.0.0.1 "$CHAT_PORT" >"$LOG_DIR/room-server.log" 2>&1 &
sleep 0.2

"$PY" -m networkwire.daemon --ipc "$IPC_HUB" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$RUN_TMP/keys-hub" --node-name peer-hub --connect-mode manual --no-mdns \
  >"$LOG_DIR/peer-hub.log" 2>&1 &
PID_HUB=$!
if ! wait_ipc "$IPC_HUB" -- "$PID_HUB"; then cat "$LOG_DIR/peer-hub.log"; exit 1; fi
sleep 0.2

INFO_HUB="$(nw "$IPC_HUB" info --json)"
PEER_HUB="$(json_get "$INFO_HUB" 'd["peer_id"]')"
ADDR_HUB="$(json_get "$INFO_HUB" 'd["listen_addrs"][0]')"

nw "$IPC_HUB" expose --name room-chat --driver tcp-out \
  --target "127.0.0.1:${CHAT_PORT}" --json >"$LOG_DIR/expose.json"

ENDPOINTS_JSON="$LOG_DIR/endpoints.json"
echo -n '[' >"$ENDPOINTS_JSON"
PIDS_CLIENT=()
IPC_SOCKS=()

for i in $(seq 1 "$CLIENTS"); do
  IPC_C="$RUN_TMP/nw-c${i}.sock"
  IPC_SOCKS+=("$IPC_C")
  "$PY" -m networkwire.daemon --ipc "$IPC_C" --listen /ip4/127.0.0.1/tcp/0 \
    --key-dir "$RUN_TMP/keys-c${i}" --node-name "peer-c${i}" --connect-mode manual --no-mdns \
    >"$LOG_DIR/peer-c${i}.log" 2>&1 &
  PIDS_CLIENT+=("$!")
done

if ! wait_ipc "${IPC_SOCKS[@]}" -- "${PIDS_CLIENT[@]}"; then
  echo "FAIL: client daemons"
  cat "$LOG_DIR"/peer-c*.log "$LOG_DIR/peer-hub.log" || true
  exit 1
fi
sleep 0.3

for i in $(seq 1 "$CLIENTS"); do
  IPC_C="$RUN_TMP/nw-c${i}.sock"
  nw "$IPC_C" dial "$ADDR_HUB" --json >"$LOG_DIR/dial-c${i}.json"
done
sleep 0.8

FIRST=1
for i in $(seq 1 "$CLIENTS"); do
  IPC_C="$RUN_TMP/nw-c${i}.sock"
  LINK_JSON="$(nw "$IPC_C" link "${PEER_HUB}:room-chat" --local tcp:127.0.0.1:0 --json)"
  printf '%s\n' "$LINK_JSON" >"$LOG_DIR/link-c${i}.json"
  LOCAL="$(json_get "$LINK_JSON" 'd["local_endpoint"]')"
  HOST="${LOCAL%:*}"
  PORT="${LOCAL##*:}"
  if [[ "$FIRST" -eq 1 ]]; then
    FIRST=0
  else
    echo -n ',' >>"$ENDPOINTS_JSON"
  fi
  echo -n "{\"id\":${i},\"host\":\"${HOST}\",\"port\":${PORT}}" >>"$ENDPOINTS_JSON"
done
echo ']' >>"$ENDPOINTS_JSON"
sleep 0.5

set +e
"$PY" "$DEMO_DIR/chat_probe.py" "$ENDPOINTS_JSON" 20 >"$LOG_DIR/probe.json" 2>"$LOG_DIR/probe.err"
RC=$?
set -e
cat "$LOG_DIR/probe.json" || true
[[ -f "$LOG_DIR/probe.err" ]] && cat "$LOG_DIR/probe.err" >&2 || true

OK="$(json_get "$(cat "$LOG_DIR/probe.json" 2>/dev/null || echo '{}')" 'd.get("ok")' 2>/dev/null || echo False)"

RESULT=FAIL
[[ "$RC" -eq 0 && "$OK" == "True" ]] && RESULT=PASS
write_result \
  "result: $RESULT" \
  "clients: $CLIENTS" \
  "probe_ok: $OK" \
  "claim: ${CLIENTS} NW links into one room-chat hub; fan-out is the room process"

[[ "$RESULT" == "PASS" ]] || { cat "$LOG_DIR"/peer-*.log "$LOG_DIR/room-server.log"; exit 1; }
echo "OK — proof in $LOG_DIR"
