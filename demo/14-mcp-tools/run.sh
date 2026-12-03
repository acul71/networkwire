#!/usr/bin/env bash
# Demo 14: nw-mcp stdio tools list_mesh_ports + create_wire.
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "14-mcp-tools"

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
sleep 0.5

set +e
"$PY" "$DEMO_DIR/probe_mcp.py" "$IPC_A" "$PEER_B" "$LOG_DIR/mcp-result.json" \
  >"$LOG_DIR/mcp-probe.out" 2>"$LOG_DIR/mcp-probe.err"
RC=$?
set -e
cat "$LOG_DIR/mcp-probe.out" || true
[[ -f "$LOG_DIR/mcp-probe.err" ]] && cat "$LOG_DIR/mcp-probe.err" >&2 || true

TOOLS_OK="$(grep -E '^tools_ok=' "$LOG_DIR/mcp-probe.out" | cut -d= -f2 || echo False)"
WIRE_OK="$(grep -E '^wire_ok=' "$LOG_DIR/mcp-probe.out" | cut -d= -f2 || echo False)"

RESULT=FAIL
[[ "$RC" -eq 0 && "$TOOLS_OK" == "True" && "$WIRE_OK" == "True" ]] && RESULT=PASS
write_result \
  "result: $RESULT" \
  "tools_ok: $TOOLS_OK" \
  "wire_ok: $WIRE_OK" \
  "claim: nw-mcp exposes list_mesh_ports/create_wire over stdio MCP"

[[ "$RESULT" == "PASS" ]] || exit 1
echo "OK — proof in $LOG_DIR"
