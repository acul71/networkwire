#!/usr/bin/env bash
# SP2: after dial, GossipSub topology advertises ports; find-ports sees remote name.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="${ROOT}/.venv/bin/python"
[[ -x "$PY" ]] || { echo "missing $PY — run: uv sync" >&2; exit 1; }

TMP="$(mktemp -d)"
trap 'kill $(jobs -p) 2>/dev/null || true; rm -rf "$TMP"' EXIT

HTTP_PORT=18766
IPC_A="$TMP/nw-a.sock"
IPC_B="$TMP/nw-b.sock"

"$PY" -m http.server "$HTTP_PORT" --bind 127.0.0.1 >/dev/null 2>&1 &
sleep 0.3

"$PY" -m networkwire.daemon --ipc "$IPC_A" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$TMP/keys-a" --node-name peer-a --connect-mode lan --no-mdns \
  >"$TMP/a.log" 2>&1 &
"$PY" -m networkwire.daemon --ipc "$IPC_B" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$TMP/keys-b" --node-name peer-b --connect-mode lan --no-mdns \
  >"$TMP/b.log" 2>&1 &

for i in $(seq 1 50); do
  [[ -S "$IPC_A" && -S "$IPC_B" ]] && break
  sleep 0.1
done
[[ -S "$IPC_A" && -S "$IPC_B" ]] || { echo "daemons failed"; cat "$TMP"/*.log; exit 1; }

INFO_B="$("$PY" -m networkwire.cli --ipc "$IPC_B" info --json)"
PEER_B="$("$PY" -c 'import json,sys; print(json.load(sys.stdin)["peer_id"])' <<<"$INFO_B")"
ADDR_B="$("$PY" -c 'import json,sys; print(json.load(sys.stdin)["listen_addrs"][0])' <<<"$INFO_B")"

"$PY" -m networkwire.cli --ipc "$IPC_B" expose --name llama-api --tag agent --tag llm \
  --driver tcp-out --target "127.0.0.1:${HTTP_PORT}" --json >/dev/null
"$PY" -m networkwire.cli --ipc "$IPC_A" dial "$ADDR_B" --json >/dev/null

FOUND=""
for i in $(seq 1 40); do
  FP="$("$PY" -m networkwire.cli --ipc "$IPC_A" find-ports --name llama-api --remote-only --json || true)"
  if echo "$FP" | "$PY" -c 'import json,sys; d=json.load(sys.stdin); raise SystemExit(0 if d.get("ports") else 1)' 2>/dev/null; then
    FOUND="$FP"
    break
  fi
  sleep 0.25
done
[[ -n "$FOUND" ]] || { echo "topology never advertised llama-api"; cat "$TMP"/*.log; exit 1; }
echo "find-ports: $FOUND"

LINK_JSON="$("$PY" -m networkwire.cli --ipc "$IPC_A" link "${PEER_B}:llama-api" --local tcp:127.0.0.1:0 --json)"
LOCAL="$("$PY" -c 'import json,sys; print(json.load(sys.stdin)["local_endpoint"])' <<<"$LINK_JSON")"
CODE="$(curl -s -o /dev/null -w '%{http_code}' "http://${LOCAL}/")"
[[ "$CODE" == "200" ]] || { echo "HTTP $CODE"; cat "$TMP"/*.log; exit 1; }
echo "smoke-discovery OK"
