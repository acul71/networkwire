#!/usr/bin/env bash
# Demo 04: scene-save → restart → scene-load restores exposes.
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "04-scenes"

HTTP_PORT="$(free_port)"
IPC="$RUN_TMP/nw.sock"
SCENES="$RUN_TMP/scenes"
KEYS="$RUN_TMP/keys"
mkdir -p "$SCENES"

"$PY" -m http.server "$HTTP_PORT" --bind 127.0.0.1 >"$LOG_DIR/http-server.log" 2>&1 &
sleep 0.2

"$PY" -m networkwire.daemon --ipc "$IPC" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$KEYS" --node-name peer-a --connect-mode manual --no-mdns \
  --scenes-dir "$SCENES" \
  >"$LOG_DIR/peer.log" 2>&1 &
PID=$!
if ! wait_ipc "$IPC" -- "$PID"; then echo "FAIL: daemon"; cat "$LOG_DIR/peer.log"; exit 1; fi
sleep 0.2

nw "$IPC" expose --name svc-a --driver tcp-out --target "127.0.0.1:${HTTP_PORT}" --json >"$LOG_DIR/expose1.json"
SAVE="$(nw "$IPC" scene-save lab --json)"
printf '%s\n' "$SAVE" >"$LOG_DIR/scene-save.json"
echo "scene-save: $SAVE"
LIST1="$(nw "$IPC" scene-list --json)"
printf '%s\n' "$LIST1" >"$LOG_DIR/scene-list1.json"
echo "scene-list: $LIST1"

kill "$PID" 2>/dev/null || true
wait "$PID" 2>/dev/null || true
rm -f "$IPC"
sleep 0.3

"$PY" -m networkwire.daemon --ipc "$IPC" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$KEYS" --node-name peer-a --connect-mode manual --no-mdns \
  --scenes-dir "$SCENES" \
  >"$LOG_DIR/peer.log" 2>&1 &
PID=$!
if ! wait_ipc "$IPC" -- "$PID"; then echo "FAIL: daemon restart"; cat "$LOG_DIR/peer.log"; exit 1; fi
sleep 0.2

PORTS_EMPTY="$(nw "$IPC" list-ports --json)"
printf '%s\n' "$PORTS_EMPTY" >"$LOG_DIR/ports-before-load.json"
echo "ports before load: $PORTS_EMPTY"
EMPTY_N="$(json_get "$PORTS_EMPTY" 'len(d.get("ports") or [])')"
[[ "$EMPTY_N" == "0" ]] || { echo "FAIL: expected no ports after restart"; exit 1; }

LOAD="$(nw "$IPC" scene-load lab --json)"
printf '%s\n' "$LOAD" >"$LOG_DIR/scene-load.json"
echo "scene-load: $LOAD"

PORTS="$(nw "$IPC" list-ports --json)"
printf '%s\n' "$PORTS" >"$LOG_DIR/ports-after-load.json"
echo "ports after load: $PORTS"
HAS="$(json_get "$PORTS" 'any(p.get("port_id")=="svc-a" for p in d.get("ports") or [])')"
[[ "$HAS" == "True" ]] || { echo "FAIL: svc-a not restored"; exit 1; }

write_result \
  "result: PASS" \
  "scene: lab" \
  "restored_port: svc-a" \
  "scenes_dir: $SCENES" \
  "claim: scene-save/load restores expose list across daemon restart"

demo_keep_wait
echo "OK — proof in $LOG_DIR"
