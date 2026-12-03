#!/usr/bin/env bash
# Demo 02: GossipSub topology — find-ports sees remote name, then HTTP link.
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "02-discovery-find-ports"

HTTP_PORT="$(free_port)"
IPC_A="$RUN_TMP/nw-a.sock"
IPC_B="$RUN_TMP/nw-b.sock"

"$PY" -m http.server "$HTTP_PORT" --bind 127.0.0.1 >"$LOG_DIR/http-server.log" 2>&1 &
sleep 0.2

"$PY" -m networkwire.daemon --ipc "$IPC_A" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$RUN_TMP/keys-a" --node-name peer-a --connect-mode lan --no-mdns \
  >"$LOG_DIR/peer-a.log" 2>&1 &
PID_A=$!
"$PY" -m networkwire.daemon --ipc "$IPC_B" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$RUN_TMP/keys-b" --node-name peer-b --connect-mode lan --no-mdns \
  >"$LOG_DIR/peer-b.log" 2>&1 &
PID_B=$!

if ! wait_ipc "$IPC_A" "$IPC_B" -- "$PID_A" "$PID_B"; then
  echo "FAIL: daemons"; cat "$LOG_DIR"/peer-*.log; exit 1
fi
sleep 0.2

INFO_B="$(nw "$IPC_B" info --json)"
PEER_B="$(json_get "$INFO_B" 'd["peer_id"]')"
ADDR_B="$(json_get "$INFO_B" 'd["listen_addrs"][0]')"
printf '%s\n' "$INFO_B" >"$LOG_DIR/info-b.json"

nw "$IPC_B" expose --name llama-api --tag agent --tag llm \
  --driver tcp-out --target "127.0.0.1:${HTTP_PORT}" --json >"$LOG_DIR/expose-b.json"
nw "$IPC_A" dial "$ADDR_B" --json >"$LOG_DIR/dial-a.json"

FOUND=""
for i in $(seq 1 40); do
  FP="$(nw "$IPC_A" find-ports --name llama-api --remote-only --json || true)"
  if echo "$FP" | "$PY" -c 'import json,sys; d=json.load(sys.stdin); raise SystemExit(0 if d.get("ports") else 1)' 2>/dev/null; then
    FOUND="$FP"
    break
  fi
  sleep 0.25
done
printf '%s\n' "$FOUND" >"$LOG_DIR/find-ports.json"
echo "find-ports: $FOUND"
[[ -n "$FOUND" ]] || { echo "FAIL: topology never advertised llama-api"; cat "$LOG_DIR"/*.log; exit 1; }

LINK_JSON="$(nw "$IPC_A" link "${PEER_B}:llama-api" --local tcp:127.0.0.1:0 --json)"
printf '%s\n' "$LINK_JSON" >"$LOG_DIR/link-a.json"
LOCAL="$(json_get "$LINK_JSON" 'd["local_endpoint"]')"
CODE="$(curl -sS -o "$LOG_DIR/http-body.txt" -w '%{http_code}' "http://${LOCAL}/" || true)"
echo "http_status=$CODE"

RESULT="$([[ "$CODE" == "200" ]] && echo PASS || echo FAIL)"
write_result \
  "result: $RESULT" \
  "http_status: $CODE" \
  "peer_b: $PEER_B" \
  "addr_b: $ADDR_B" \
  "local_endpoint: $LOCAL" \
  "claim: find-ports sees remote llama-api after dial; HTTP 200 through link"

[[ "$CODE" == "200" ]] || exit 1
demo_keep_wait
echo "OK — proof in $LOG_DIR"
