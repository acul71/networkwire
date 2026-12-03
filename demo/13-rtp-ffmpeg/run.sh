#!/usr/bin/env bash
# Demo 13: short MPEG-TS/UDP audio via FFmpeg through NetworkWire UDP splice.
# Missing ffmpeg → SKIP when ALLOW_SKIP=1 (default), else FAIL.
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "13-rtp-ffmpeg"

ALLOW_SKIP="${ALLOW_SKIP:-1}"

if ! command -v ffmpeg >/dev/null 2>&1; then
  write_result \
    "result: SKIP" \
    "reason: ffmpeg not found" \
    "claim: FFmpeg UDP media demo requires ffmpeg on PATH"
  if [[ "$ALLOW_SKIP" == "1" ]]; then
    echo "SKIP — ffmpeg missing (ALLOW_SKIP=1)"
    exit 0
  fi
  exit 1
fi

SINK_PORT="$(free_port)"
IPC_A="$RUN_TMP/nw-a.sock"
IPC_B="$RUN_TMP/nw-b.sock"
PKT_LOG="$LOG_DIR/udp-packets.txt"

# Count inbound UDP packets (MPEG-TS over UDP) and discard payload.
"$PY" - <<PY >"$LOG_DIR/udp-sink.log" 2>&1 &
import socket, time
port = $SINK_PORT
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind(("127.0.0.1", port))
s.settimeout(0.5)
deadline = time.time() + 12
n = 0
total = 0
while time.time() < deadline:
    try:
        data, _ = s.recvfrom(65535)
        n += 1
        total += len(data)
        if n >= 8:
            break
    except socket.timeout:
        if n:
            break
open("$PKT_LOG", "w").write(f"packets={n}\nbytes={total}\n")
print(f"sink done packets={n} bytes={total}", flush=True)
PY
SINK_PID=$!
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

nw "$IPC_B" expose --name media-out --driver udp-out --target "127.0.0.1:${SINK_PORT}" --json >"$LOG_DIR/expose.json"
nw "$IPC_A" dial "$ADDR_B" --json >"$LOG_DIR/dial.json"
LINK_JSON="$(nw "$IPC_A" link "${PEER_B}:media-out" --local udp:127.0.0.1:0 --json)"
printf '%s\n' "$LINK_JSON" >"$LOG_DIR/link.json"
LOCAL="$(json_get "$LINK_JSON" 'd["local_endpoint"]')"
LOCAL_HOST="${LOCAL%:*}"
LOCAL_PORT="${LOCAL##*:}"
sleep 0.4

# 1s sine → MPEG-TS over UDP to the NetworkWire local bind (null sink on far side).
FF_CMD=(ffmpeg -hide_banner -loglevel error -y
  -f lavfi -i "sine=frequency=440:duration=1"
  -c:a aac -f mpegts "udp://${LOCAL_HOST}:${LOCAL_PORT}?pkt_size=1316")
printf '%s\n' "${FF_CMD[*]}" >"$LOG_DIR/ffmpeg.cmdline"
"${FF_CMD[@]}" >"$LOG_DIR/ffmpeg.log" 2>&1 || true

# Wait for sink counter
wait "$SINK_PID" 2>/dev/null || true
sleep 0.2
PKTS=0
BYTES=0
if [[ -f "$PKT_LOG" ]]; then
  PKTS="$(grep -E '^packets=' "$PKT_LOG" | cut -d= -f2)"
  BYTES="$(grep -E '^bytes=' "$PKT_LOG" | cut -d= -f2)"
fi
echo "packets=$PKTS bytes=$BYTES"

RESULT=FAIL
[[ "${PKTS:-0}" -ge 1 ]] && RESULT=PASS
write_result \
  "result: $RESULT" \
  "packets: ${PKTS:-0}" \
  "bytes: ${BYTES:-0}" \
  "ffmpeg: $(command -v ffmpeg)" \
  "local_udp: $LOCAL" \
  "cmdline: ${FF_CMD[*]}" \
  "claim: FFmpeg MPEG-TS/UDP audio packets crossed udp splice (latency/jitter not transparent LAN)"

[[ "$RESULT" == "PASS" ]] || { cat "$LOG_DIR"/peer-*.log "$LOG_DIR/ffmpeg.log" "$LOG_DIR/udp-sink.log"; exit 1; }
echo "OK — proof in $LOG_DIR"
