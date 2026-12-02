#!/usr/bin/env bash
# SP2: 3-process local circuit — relay + provider (reserve) + client (dial-via-relay).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="${ROOT}/.venv/bin/python"
[[ -x "$PY" ]] || { echo "missing $PY — run: uv sync" >&2; exit 1; }

TMP="$(mktemp -d)"
trap 'kill $(jobs -p) 2>/dev/null || true; rm -rf "$TMP"' EXIT

HTTP_PORT=18767
IPC_A="$TMP/nw-a.sock"
IPC_B="$TMP/nw-b.sock"

"$PY" -m http.server "$HTTP_PORT" --bind 127.0.0.1 >/dev/null 2>&1 &
sleep 0.2

"$PY" -m networkwire.daemon --role relay --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$TMP/keys-r" --identity-name relay \
  >"$TMP/r.log" 2>&1 &

for i in $(seq 1 50); do
  RELAY_ADDR="$(grep -m1 '^relay=' "$TMP/r.log" 2>/dev/null | sed 's/^relay=//' || true)"
  [[ -n "${RELAY_ADDR:-}" ]] && break
  sleep 0.1
done
[[ -n "${RELAY_ADDR:-}" ]] || { echo "relay failed"; cat "$TMP/r.log"; exit 1; }
echo "using relay $RELAY_ADDR"

# Provider reserves on relay first (peer-lm pattern)
"$PY" -m networkwire.daemon --ipc "$IPC_B" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$TMP/keys-b" --node-name peer-b --connect-mode manual \
  --relay "$RELAY_ADDR" --reserve-relay --no-mdns --no-dcutr \
  >"$TMP/b.log" 2>&1 &

for i in $(seq 1 60); do
  if grep -q 'relay reservation accepted' "$TMP/b.log" 2>/dev/null && [[ -S "$IPC_B" ]]; then
    break
  fi
  sleep 0.25
done
if ! grep -q 'relay reservation accepted' "$TMP/b.log" 2>/dev/null; then
  echo "provider never got relay reservation"
  cat "$TMP/b.log" "$TMP/r.log"
  exit 1
fi

"$PY" -m networkwire.daemon --ipc "$IPC_A" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$TMP/keys-a" --node-name peer-a --connect-mode manual \
  --relay "$RELAY_ADDR" --dial-via-relay --no-mdns --no-dcutr \
  >"$TMP/a.log" 2>&1 &

for i in $(seq 1 50); do
  [[ -S "$IPC_A" ]] && break
  sleep 0.1
done
[[ -S "$IPC_A" ]] || { echo "client failed"; cat "$TMP/a.log"; exit 1; }

INFO_B="$("$PY" -m networkwire.cli --ipc "$IPC_B" info --json)"
PEER_B="$("$PY" -c 'import json,sys; print(json.load(sys.stdin)["peer_id"])' <<<"$INFO_B")"

"$PY" -m networkwire.cli --ipc "$IPC_B" expose --name echo-http \
  --driver tcp-out --target "127.0.0.1:${HTTP_PORT}" --json >/dev/null

# link dials via CircuitV2Transport (host.connect strips /p2p-circuit)
LINK_JSON="$("$PY" -m networkwire.cli --ipc "$IPC_A" link "${PEER_B}:echo-http" --local tcp:127.0.0.1:0 --json)"
LOCAL="$("$PY" -c 'import json,sys; print(json.load(sys.stdin)["local_endpoint"])' <<<"$LINK_JSON")"

CODE=""
for i in $(seq 1 20); do
  CODE="$(curl -s -o /dev/null -w '%{http_code}' "http://${LOCAL}/" || true)"
  [[ "$CODE" == "200" ]] && break
  sleep 0.3
done
[[ "$CODE" == "200" ]] || { echo "HTTP $CODE"; cat "$TMP"/*.log; exit 1; }
echo "smoke-relay-local OK"
