#!/usr/bin/env bash
# Demo 08: tap filter captures bytes on an active TCP splice.
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "08-filters-tap"

HTTP_PORT="$(free_port)"
IPC_A="$RUN_TMP/nw-a.sock"
IPC_B="$RUN_TMP/nw-b.sock"
TAP_PATH="$LOG_DIR/tap.bin"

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
LINK_JSON="$(nw "$IPC_A" link "${PEER_B}:echo-http" --local tcp:127.0.0.1:0 --json)"
printf '%s\n' "$LINK_JSON" >"$LOG_DIR/link.json"
LOCAL="$(json_get "$LINK_JSON" 'd["local_endpoint"]')"
LINK_ID="$(json_get "$LINK_JSON" 'd["link_id"]')"

TAP_JSON="$(nw "$IPC_A" tap "$LINK_ID" --filter tap --path "$TAP_PATH" --json)"
printf '%s\n' "$TAP_JSON" >"$LOG_DIR/tap.json"
echo "tap: $TAP_JSON"

CODE="$(curl -sS -o "$LOG_DIR/http-body.txt" -w '%{http_code}' "http://${LOCAL}/" || true)"
echo "http_status=$CODE"
sleep 0.3
TAP_SIZE=0
[[ -f "$TAP_PATH" ]] && TAP_SIZE="$(wc -c <"$TAP_PATH" | tr -d ' ')"
echo "tap_bytes=$TAP_SIZE"

RESULT=FAIL
[[ "$CODE" == "200" && "$TAP_SIZE" -gt 0 ]] && RESULT=PASS
write_result \
  "result: $RESULT" \
  "http_status: $CODE" \
  "tap_bytes: $TAP_SIZE" \
  "link_id: $LINK_ID" \
  "tap_path: $TAP_PATH" \
  "claim: nwctl tap writes non-empty capture while HTTP 200 through link"

[[ "$RESULT" == "PASS" ]] || exit 1
echo "OK — proof in $LOG_DIR"
