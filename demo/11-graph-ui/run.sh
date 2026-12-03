#!/usr/bin/env bash
# Demo 11: SVG patchbay UI + WebSocket topology feed sees dialed peer.
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "11-graph-ui"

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
sleep 0.6

HTML_CODE="$(curl -sS -o "$LOG_DIR/index.html" -w '%{http_code}' "http://127.0.0.1:${UI_A}/" || true)"
CSS_CODE="$(curl -sS -o /dev/null -w '%{http_code}' "http://127.0.0.1:${UI_A}/static/patchbay.css" || true)"
JS_CODE="$(curl -sS -o /dev/null -w '%{http_code}' "http://127.0.0.1:${UI_A}/static/patchbay.js" || true)"
TOPO="$(curl -sS "http://127.0.0.1:${UI_A}/api/topology" || true)"
printf '%s\n' "$TOPO" >"$LOG_DIR/topology.json"

HAS_PATCHBAY="$(grep -q 'patchbay.js' "$LOG_DIR/index.html" && echo True || echo False)"
HAS_PEER="$(json_get "$TOPO" "any(p.get('peer_id')=='$PEER_B' for p in d.get('peers') or [])")"

"$PY" - "$UI_A" "$PEER_B" "$LOG_DIR/ws-topology.json" <<'PY'
import asyncio, base64, hashlib, json, os, struct, sys

ui_port, peer_b, out_path = sys.argv[1], sys.argv[2], sys.argv[3]

async def main() -> None:
    reader, writer = await asyncio.open_connection("127.0.0.1", int(ui_port))
    key = base64.b64encode(os.urandom(16)).decode()
    req = (
        f"GET /ws/topology HTTP/1.1\r\n"
        f"Host: 127.0.0.1:{ui_port}\r\n"
        f"Upgrade: websocket\r\n"
        f"Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        f"Sec-WebSocket-Version: 13\r\n\r\n"
    ).encode()
    writer.write(req)
    await writer.drain()
    # read handshake
    buf = b""
    while b"\r\n\r\n" not in buf:
        chunk = await reader.read(4096)
        if not chunk:
            raise SystemExit("ws handshake closed")
        buf += chunk
    if b"101" not in buf.split(b"\r\n", 1)[0]:
        raise SystemExit(f"bad handshake: {buf[:200]!r}")
    # one text frame
    hdr = await reader.readexactly(2)
    b0, b1 = hdr
    assert (b0 & 0x0F) == 0x1
    length = b1 & 0x7F
    if length == 126:
        length = struct.unpack("!H", await reader.readexactly(2))[0]
    elif length == 127:
        length = struct.unpack("!Q", await reader.readexactly(8))[0]
    payload = await reader.readexactly(length)
    data = json.loads(payload.decode())
    open(out_path, "w").write(json.dumps(data, indent=2))
    peers = data.get("peers") or []
    ok = any(p.get("peer_id") == peer_b for p in peers)
    print("ws_peer=" + str(ok))
    print("ws_trust=" + str(data.get("trust_mode")))
    writer.close()
    try:
        await writer.wait_closed()
    except Exception:
        pass

asyncio.run(main())
PY
WS_PEER="$(grep -E '^ws_peer=' "$LOG_DIR/console.log" | tail -1 | cut -d= -f2 || true)"
# The python print goes to console via tee — also capture from last command stdout:
# re-run parse from file
WS_PEER="$(json_get "$(cat "$LOG_DIR/ws-topology.json")" "any(p.get('peer_id')=='$PEER_B' for p in d.get('peers') or [])")"

echo "html_status=$HTML_CODE css=$CSS_CODE js=$JS_CODE"
echo "http_peer=$HAS_PEER ws_peer=$WS_PEER"

RESULT=FAIL
[[ "$HTML_CODE" == "200" && "$CSS_CODE" == "200" && "$JS_CODE" == "200" \
  && "$HAS_PATCHBAY" == "True" && "$HAS_PEER" == "True" && "$WS_PEER" == "True" ]] && RESULT=PASS

write_result \
  "result: $RESULT" \
  "html_status: $HTML_CODE" \
  "static_css: $CSS_CODE" \
  "static_js: $JS_CODE" \
  "ui: http://127.0.0.1:${UI_A}/" \
  "peer_b_http: $HAS_PEER" \
  "peer_b_ws: $WS_PEER" \
  "claim: patchbay assets + WS/HTTP topology list dialed peer (KEEP=1 for drag test)"

[[ "$RESULT" == "PASS" ]] || exit 1
demo_keep_wait
echo "OK — proof in $LOG_DIR"
