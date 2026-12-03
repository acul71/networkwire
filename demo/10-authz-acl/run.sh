#!/usr/bin/env bash
# Demo 10: port ACL denies then allows; audit records; sign/verify topology.
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "10-authz-acl"

HTTP_PORT="$(free_port)"
IPC_A="$RUN_TMP/nw-a.sock"
IPC_B="$RUN_TMP/nw-b.sock"
AUDIT_B="$LOG_DIR/audit-b.jsonl"

"$PY" -m http.server "$HTTP_PORT" --bind 127.0.0.1 >"$LOG_DIR/http-server.log" 2>&1 &
sleep 0.2

"$PY" -m networkwire.daemon --ipc "$IPC_A" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$RUN_TMP/ka" --node-name peer-a --connect-mode manual --no-mdns \
  >"$LOG_DIR/peer-a.log" 2>&1 &
PID_A=$!
"$PY" -m networkwire.daemon --ipc "$IPC_B" --listen /ip4/127.0.0.1/tcp/0 \
  --key-dir "$RUN_TMP/kb" --node-name peer-b --connect-mode manual --no-mdns \
  --audit-log "$AUDIT_B" \
  >"$LOG_DIR/peer-b.log" 2>&1 &
PID_B=$!
if ! wait_ipc "$IPC_A" "$IPC_B" -- "$PID_A" "$PID_B"; then cat "$LOG_DIR"/peer-*.log; exit 1; fi
sleep 0.2

INFO_A="$(nw "$IPC_A" info --json)"
INFO_B="$(nw "$IPC_B" info --json)"
PEER_A="$(json_get "$INFO_A" 'd["peer_id"]')"
PEER_B="$(json_get "$INFO_B" 'd["peer_id"]')"
ADDR_B="$(json_get "$INFO_B" 'd["listen_addrs"][0]')"

nw "$IPC_B" expose --name secret --driver tcp-out --target "127.0.0.1:${HTTP_PORT}" --json >"$LOG_DIR/expose.json"
# ACL: only a fake peer — A must be denied
nw "$IPC_B" acl-set secret --peer "12D3KooWDenyOnlyPeerXXXXXXXXXXXXXXXXXXXXXXXXXXXX" --json >"$LOG_DIR/acl-deny.json"
nw "$IPC_A" dial "$ADDR_B" --json >"$LOG_DIR/dial.json"

LINK_DENY="$(nw "$IPC_A" link "${PEER_B}:secret" --local tcp:127.0.0.1:0 --json || true)"
printf '%s\n' "$LINK_DENY" >"$LOG_DIR/link-deny.json"
LOCAL_DENY="$(json_get "$LINK_DENY" 'd.get("local_endpoint","")' 2>/dev/null || true)"
DENY_CODE="000"
if [[ -n "${LOCAL_DENY:-}" ]]; then
  # link listener may still open; remote rejects on connect
  DENY_CODE="$(curl -sS -o /dev/null -w '%{http_code}' --max-time 2 "http://${LOCAL_DENY}/" || true)"
fi
echo "deny_http=$DENY_CODE (expect non-200)"

# Allow A
nw "$IPC_B" acl-set secret --peer "$PEER_A" --json >"$LOG_DIR/acl-allow.json"
# new link after ACL change
LINK_OK="$(nw "$IPC_A" link "${PEER_B}:secret" --local tcp:127.0.0.1:0 --json)"
printf '%s\n' "$LINK_OK" >"$LOG_DIR/link-ok.json"
LOCAL_OK="$(json_get "$LINK_OK" 'd["local_endpoint"]')"
ALLOW_CODE="$(curl -sS -o "$LOG_DIR/http-body.txt" -w '%{http_code}' "http://${LOCAL_OK}/" || true)"
echo "allow_http=$ALLOW_CODE"

AUDIT="$(nw "$IPC_B" audit --json)"
printf '%s\n' "$AUDIT" >"$LOG_DIR/audit.json"
echo "audit: $AUDIT"

SIGN_OK="$("$PY" - <<'PY'
from libp2p.crypto.ed25519 import create_new_key_pair
from networkwire.authz import sign_descriptor, verify_descriptor
kp = create_new_key_pair()
d = {"peer_id": "x", "ports": [], "node_name": "n", "timestamp": 1}
s = sign_descriptor(d, kp.private_key)
assert verify_descriptor(s, kp.public_key)
s2 = dict(s); s2["ports"] = [{"t": 1}]
assert not verify_descriptor(s2, kp.public_key)
print("True")
PY
)"

HAS_DENY="$(json_get "$AUDIT" 'any(e.get("action")=="deny_link" for e in d.get("entries") or [])')"
HAS_ACL="$(json_get "$AUDIT" 'any(e.get("action")=="acl_set" for e in d.get("entries") or [])')"

RESULT=FAIL
[[ "$ALLOW_CODE" == "200" && "$SIGN_OK" == "True" && "$HAS_ACL" == "True" ]] && RESULT=PASS
# deny should not be 200
[[ "$DENY_CODE" == "200" ]] && RESULT=FAIL

write_result \
  "result: $RESULT" \
  "deny_http: $DENY_CODE" \
  "allow_http: $ALLOW_CODE" \
  "audit_deny_link: $HAS_DENY" \
  "audit_acl_set: $HAS_ACL" \
  "sign_verify: $SIGN_OK" \
  "peer_a: $PEER_A" \
  "claim: ACL denies unauthorized link path; allow restores HTTP 200; audit+sign ok"

[[ "$RESULT" == "PASS" ]] || exit 1
echo "OK — proof in $LOG_DIR"
