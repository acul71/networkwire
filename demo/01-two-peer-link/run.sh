#!/usr/bin/env bash
# Demo 01: two peers, dial, expose, link, HTTP proof (+ optional UI hold).
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "01-two-peer-link"

HTTP_PORT="$(free_port)"
UI_A="$(free_port)"
UI_B="$(free_port)"
IPC_A="$RUN_TMP/nw-a.sock"
IPC_B="$RUN_TMP/nw-b.sock"
KEY_A="$RUN_TMP/keys-a"
KEY_B="$RUN_TMP/keys-b"

"$PY" -m http.server "$HTTP_PORT" --bind 127.0.0.1 >"$LOG_DIR/http-server.log" 2>&1 &
sleep 0.2

"$PY" -m networkwire.daemon \
  --ipc "$IPC_A" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$KEY_A" --node-name peer-a --connect-mode manual --no-mdns \
  --ui-port "$UI_A" \
  >"$LOG_DIR/peer-a.log" 2>&1 &
PID_A=$!
"$PY" -m networkwire.daemon \
  --ipc "$IPC_B" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$KEY_B" --node-name peer-b --connect-mode manual --no-mdns \
  --ui-port "$UI_B" \
  >"$LOG_DIR/peer-b.log" 2>&1 &
PID_B=$!

if ! wait_ipc "$IPC_A" "$IPC_B" -- "$PID_A" "$PID_B"; then
  echo "FAIL: daemons did not stay up with IPC sockets"
  cat "$LOG_DIR/peer-a.log" "$LOG_DIR/peer-b.log" || true
  exit 1
fi
sleep 0.2

INFO_A="$(nw "$IPC_A" info --json)"
INFO_B="$(nw "$IPC_B" info --json)"
printf '%s\n' "$INFO_A" >"$LOG_DIR/info-a.json"
printf '%s\n' "$INFO_B" >"$LOG_DIR/info-b.json"

PEER_A="$(json_get "$INFO_A" 'd["peer_id"]')"
PEER_B="$(json_get "$INFO_B" 'd["peer_id"]')"
ADDR_B="$(json_get "$INFO_B" 'd["listen_addrs"][0]')"

echo "http_backend=127.0.0.1:${HTTP_PORT}"
echo "peer-a=$PEER_A  ui=http://127.0.0.1:${UI_A}/"
echo "peer-b=$PEER_B  ui=http://127.0.0.1:${UI_B}/"
echo "addr-b=$ADDR_B"
echo

EXPOSE_JSON="$(nw "$IPC_B" expose --name echo-http --driver tcp-out --target "127.0.0.1:${HTTP_PORT}" --json)"
printf '%s\n' "$EXPOSE_JSON" >"$LOG_DIR/expose-b.json"
echo "expose: $EXPOSE_JSON"

DIAL_JSON="$(nw "$IPC_A" dial "$ADDR_B" --json)"
printf '%s\n' "$DIAL_JSON" >"$LOG_DIR/dial-a.json"
echo "dial: $DIAL_JSON"

sleep 0.5
PEERS_A="$(nw "$IPC_A" peers --json || true)"
printf '%s\n' "$PEERS_A" >"$LOG_DIR/peers-a.json"
echo "peers-a: $PEERS_A"

LINK_JSON="$(nw "$IPC_A" link "${PEER_B}:echo-http" --local tcp:127.0.0.1:0 --json)"
printf '%s\n' "$LINK_JSON" >"$LOG_DIR/link-a.json"
LOCAL="$(json_get "$LINK_JSON" 'd["local_endpoint"]')"
LINK_ID="$(json_get "$LINK_JSON" 'd["link_id"]')"
echo "link: $LINK_JSON"
echo "curl http://${LOCAL}/"

CODE="$(curl -sS -o "$LOG_DIR/http-body.txt" -w '%{http_code}' "http://${LOCAL}/" || true)"
echo "http_status=$CODE"
head -c 400 "$LOG_DIR/http-body.txt" >"$LOG_DIR/http-body.head.txt" || true
echo

RESULT="$([[ "$CODE" == "200" ]] && echo PASS || echo FAIL)"
write_result \
  "result: $RESULT" \
  "http_status: $CODE" \
  "peer_a: $PEER_A" \
  "peer_b: $PEER_B" \
  "addr_b: $ADDR_B" \
  "local_endpoint: $LOCAL" \
  "link_id: $LINK_ID" \
  "ui_a: http://127.0.0.1:${UI_A}/" \
  "ui_b: http://127.0.0.1:${UI_B}/" \
  "claim: dial+expose+link splices HTTP from peer-a local bind to peer-b http.server"

[[ "$CODE" == "200" ]] || { echo "FAIL: expected HTTP 200 through splice"; exit 1; }

demo_keep_wait
nw "$IPC_A" unlink "$LINK_ID" --json >"$LOG_DIR/unlink-a.json" || true
echo "OK — proof in $LOG_DIR"
