#!/usr/bin/env bash
# SP4: real UDP round-trip via udp: local bind + udp-out (aligned with demo 05).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="${ROOT}/.venv/bin/python"
[[ -x "$PY" ]] || { echo "missing venv"; exit 1; }

TMP="$(mktemp -d)"
trap 'kill $(jobs -p) 2>/dev/null || true; wait 2>/dev/null || true; rm -rf "$TMP"' EXIT

ECHO_PORT="$("$PY" -c 'import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()')"

"$PY" - <<PY &
import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind(("127.0.0.1", $ECHO_PORT))
while True:
    data, addr = s.recvfrom(65535)
    s.sendto(data, addr)
PY
sleep 0.2

IPC_A="$TMP/a.sock"; IPC_B="$TMP/b.sock"
"$PY" -m networkwire.daemon --ipc "$IPC_A" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$TMP/ka" --no-mdns --connect-mode manual >"$TMP/a.log" 2>&1 &
"$PY" -m networkwire.daemon --ipc "$IPC_B" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$TMP/kb" --no-mdns --connect-mode manual >"$TMP/b.log" 2>&1 &
for i in $(seq 1 50); do [[ -S "$IPC_A" && -S "$IPC_B" ]] && break; sleep 0.1; done

INFO_B="$("$PY" -m networkwire.cli --ipc "$IPC_B" info --json)"
PEER_B="$("$PY" -c 'import json,sys; print(json.load(sys.stdin)["peer_id"])' <<<"$INFO_B")"
ADDR_B="$("$PY" -c 'import json,sys; print(json.load(sys.stdin)["listen_addrs"][0])' <<<"$INFO_B")"

"$PY" -m networkwire.cli --ipc "$IPC_B" expose --name udp-echo --driver udp-out \
  --target "127.0.0.1:${ECHO_PORT}" --json >/dev/null
"$PY" -m networkwire.cli --ipc "$IPC_A" dial "$ADDR_B" --json >/dev/null
LINK="$("$PY" -m networkwire.cli --ipc "$IPC_A" link "${PEER_B}:udp-echo" \
  --local udp:127.0.0.1:0 --json)"
LOCAL="$("$PY" -c 'import json,sys; print(json.load(sys.stdin)["local_endpoint"])' <<<"$LINK")"
HOST="${LOCAL%:*}"; PORT="${LOCAL##*:}"

"$PY" - <<PY
import socket, time
msg = b"smoke-udp-roundtrip"
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(3.0)
time.sleep(0.4)
s.sendto(msg, ("$HOST", int("$PORT")))
data, _ = s.recvfrom(65535)
assert data == msg, data
print("smoke-udp OK (udp round-trip)")
PY
