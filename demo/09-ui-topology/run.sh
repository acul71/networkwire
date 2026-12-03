#!/usr/bin/env bash
# Demo 09: HTTP UI serves HTML + /api/topology with peer/ports after dial.
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "09-ui-topology"

HTTP_PORT="$(free_port)"
UI_A="$(free_port)"
IPC_A="$RUN_TMP/nw-a.sock"
IPC_B="$RUN_TMP/nw-b.sock"

"$PY" -m http.server "$HTTP_PORT" --bind 127.0.0.1 >"$LOG_DIR/http-server.log" 2>&1 &
sleep 0.2

"$PY" -m networkwire.daemon --ipc "$IPC_A" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$RUN_TMP/ka" --node-name peer-a --connect-mode manual --no-mdns \
  --ui-port "$UI_A" \
  >"$LOG_DIR/peer-a.log" 2>&1 &
PID_A=$!
"$PY" -m networkwire.daemon --ipc "$IPC_B" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$RUN_TMP/kb" --node-name peer-b --connect-mode manual --no-mdns \
  >"$LOG_DIR/peer-b.log" 2>&1 &
PID_B=$!
if ! wait_ipc "$IPC_A" "$IPC_B" -- "$PID_A" "$PID_B"; then cat "$LOG_DIR"/peer-*.log; exit 1; fi
sleep 0.3

INFO_B="$(nw "$IPC_B" info --json)"
PEER_B="$(json_get "$INFO_B" 'd["peer_id"]')"
ADDR_B="$(json_get "$INFO_B" 'd["listen_addrs"][0]')"

nw "$IPC_B" expose --name echo-http --driver tcp-out --target "127.0.0.1:${HTTP_PORT}" --json >"$LOG_DIR/expose.json"
nw "$IPC_A" dial "$ADDR_B" --json >"$LOG_DIR/dial.json"
sleep 0.5

HTML_CODE="$(curl -sS -o "$LOG_DIR/index.html" -w '%{http_code}' "http://127.0.0.1:${UI_A}/" || true)"
TOPO="$(curl -sS "http://127.0.0.1:${UI_A}/api/topology" || true)"
printf '%s\n' "$TOPO" >"$LOG_DIR/topology.json"
echo "html_status=$HTML_CODE"
echo "topology: $TOPO"

HAS_HTML="$(grep -q 'NetworkWire' "$LOG_DIR/index.html" && echo True || echo False)"
HAS_PEER="$(json_get "$TOPO" "any(p.get('peer_id')=='$PEER_B' for p in d.get('peers') or [])")"

RESULT=FAIL
[[ "$HTML_CODE" == "200" && "$HAS_HTML" == "True" && "$HAS_PEER" == "True" ]] && RESULT=PASS
write_result \
  "result: $RESULT" \
  "html_status: $HTML_CODE" \
  "ui: http://127.0.0.1:${UI_A}/" \
  "peer_b_in_topology: $HAS_PEER" \
  "claim: UI HTML + /api/topology lists dialed peer"

[[ "$RESULT" == "PASS" ]] || exit 1
demo_keep_wait
echo "OK — proof in $LOG_DIR"
