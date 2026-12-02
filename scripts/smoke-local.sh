#!/usr/bin/env bash
# Two-node LAN smoke: HTTP service on B, patched from A via NetworkWire.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

PY="${ROOT}/.venv/bin/python"
if [[ ! -x "$PY" ]]; then
  echo "missing $PY — run: uv sync" >&2
  exit 1
fi

TMP="$(mktemp -d)"
trap 'kill $(jobs -p) 2>/dev/null || true; rm -rf "$TMP"' EXIT

HTTP_PORT=18765
IPC_A="$TMP/nw-a.sock"
IPC_B="$TMP/nw-b.sock"
KEY_A="$TMP/keys-a"
KEY_B="$TMP/keys-b"

"$PY" -m http.server "$HTTP_PORT" --bind 127.0.0.1 >/dev/null 2>&1 &
sleep 0.3

"$PY" -m networkwire.daemon \
  --ipc "$IPC_A" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$KEY_A" --node-name peer-a --no-mdns \
  >"$TMP/a.log" 2>&1 &
"$PY" -m networkwire.daemon \
  --ipc "$IPC_B" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$KEY_B" --node-name peer-b --no-mdns \
  >"$TMP/b.log" 2>&1 &

for i in $(seq 1 50); do
  [[ -S "$IPC_A" && -S "$IPC_B" ]] && break
  sleep 0.1
done
[[ -S "$IPC_A" && -S "$IPC_B" ]] || { echo "daemons failed to start"; cat "$TMP/a.log" "$TMP/b.log"; exit 1; }

INFO_B="$("$PY" -m networkwire.cli --ipc "$IPC_B" info --json)"
PEER_B="$("$PY" -c 'import json,sys; print(json.load(sys.stdin)["peer_id"])' <<<"$INFO_B")"
ADDR_B="$("$PY" -c 'import json,sys; print(json.load(sys.stdin)["listen_addrs"][0])' <<<"$INFO_B")"

"$PY" -m networkwire.cli --ipc "$IPC_B" expose --name echo-http --driver tcp-out --target "127.0.0.1:${HTTP_PORT}" --json >/dev/null
"$PY" -m networkwire.cli --ipc "$IPC_A" dial "$ADDR_B" --json >/dev/null
LINK_JSON="$("$PY" -m networkwire.cli --ipc "$IPC_A" link "${PEER_B}:echo-http" --local tcp:127.0.0.1:0 --json)"
LOCAL="$("$PY" -c 'import json,sys; print(json.load(sys.stdin)["local_endpoint"])' <<<"$LINK_JSON")"
LINK_ID="$("$PY" -c 'import json,sys; print(json.load(sys.stdin)["link_id"])' <<<"$LINK_JSON")"

echo "linked local=http://${LOCAL}/ -> peer ${PEER_B}:echo-http"
CODE="$(curl -s -o "$TMP/body" -w '%{http_code}' "http://${LOCAL}/")"
[[ "$CODE" == "200" ]] || { echo "expected HTTP 200, got $CODE"; cat "$TMP/a.log" "$TMP/b.log"; exit 1; }
grep -q "Directory listing" "$TMP/body" || head -c 200 "$TMP/body"

"$PY" -m networkwire.cli --ipc "$IPC_A" unlink "$LINK_ID" --json >/dev/null
echo "smoke-local OK"
