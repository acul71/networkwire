#!/usr/bin/env bash
# Demo 03: local Circuit Relay v2 — reserve + dial-via-relay → HTTP 200.
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "03-relay-circuit"

HTTP_PORT="$(free_port)"
IPC_A="$RUN_TMP/nw-a.sock"
IPC_B="$RUN_TMP/nw-b.sock"

"$PY" -m http.server "$HTTP_PORT" --bind 127.0.0.1 >"$LOG_DIR/http-server.log" 2>&1 &
sleep 0.2

"$PY" -m networkwire.daemon --role relay --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$RUN_TMP/keys-r" --identity-name relay \
  >"$LOG_DIR/relay.log" 2>&1 &
PID_R=$!

RELAY_ADDR=""
for i in $(seq 1 50); do
  RELAY_ADDR="$(grep -m1 '^relay=' "$LOG_DIR/relay.log" 2>/dev/null | sed 's/^relay=//' || true)"
  [[ -n "${RELAY_ADDR:-}" ]] && break
  sleep 0.1
done
[[ -n "${RELAY_ADDR:-}" ]] || { echo "FAIL: relay"; cat "$LOG_DIR/relay.log"; exit 1; }
echo "using relay $RELAY_ADDR"

"$PY" -m networkwire.daemon --ipc "$IPC_B" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$RUN_TMP/keys-b" --node-name peer-b --connect-mode manual \
  --relay "$RELAY_ADDR" --reserve-relay --no-mdns --no-dcutr \
  >"$LOG_DIR/peer-b.log" 2>&1 &
PID_B=$!

for i in $(seq 1 60); do
  if grep -q 'relay reservation accepted' "$LOG_DIR/peer-b.log" 2>/dev/null && [[ -S "$IPC_B" ]]; then
    break
  fi
  sleep 0.25
done
if ! grep -q 'relay reservation accepted' "$LOG_DIR/peer-b.log" 2>/dev/null; then
  echo "FAIL: provider never got relay reservation"
  cat "$LOG_DIR/peer-b.log" "$LOG_DIR/relay.log"
  exit 1
fi

"$PY" -m networkwire.daemon --ipc "$IPC_A" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$RUN_TMP/keys-a" --node-name peer-a --connect-mode manual \
  --relay "$RELAY_ADDR" --dial-via-relay --no-mdns --no-dcutr \
  >"$LOG_DIR/peer-a.log" 2>&1 &
PID_A=$!

if ! wait_ipc "$IPC_A" -- "$PID_A"; then
  echo "FAIL: client"; cat "$LOG_DIR/peer-a.log"; exit 1
fi
sleep 0.2

INFO_B="$(nw "$IPC_B" info --json)"
PEER_B="$(json_get "$INFO_B" 'd["peer_id"]')"
printf '%s\n' "$INFO_B" >"$LOG_DIR/info-b.json"

nw "$IPC_B" expose --name echo-http --driver tcp-out \
  --target "127.0.0.1:${HTTP_PORT}" --json >"$LOG_DIR/expose-b.json"

LINK_JSON="$(nw "$IPC_A" link "${PEER_B}:echo-http" --local tcp:127.0.0.1:0 --json)"
printf '%s\n' "$LINK_JSON" >"$LOG_DIR/link-a.json"
LOCAL="$(json_get "$LINK_JSON" 'd["local_endpoint"]')"

CODE=""
for i in $(seq 1 20); do
  CODE="$(curl -sS -o "$LOG_DIR/http-body.txt" -w '%{http_code}' "http://${LOCAL}/" || true)"
  [[ "$CODE" == "200" ]] && break
  sleep 0.3
done
echo "http_status=$CODE"

RESULT="$([[ "$CODE" == "200" ]] && echo PASS || echo FAIL)"
write_result \
  "result: $RESULT" \
  "http_status: $CODE" \
  "relay: $RELAY_ADDR" \
  "peer_b: $PEER_B" \
  "local_endpoint: $LOCAL" \
  "claim: CircuitV2 reserve+dial-via-relay splices HTTP 200"

[[ "$CODE" == "200" ]] || { cat "$LOG_DIR"/*.log; exit 1; }
demo_keep_wait
echo "OK — proof in $LOG_DIR"
