#!/usr/bin/env bash
# Demo 12: DNS A query through UDP splice (stdlib responder, no dig required).
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "12-dns-udp"

DNS_PORT="$(free_port)"
IPC_A="$RUN_TMP/nw-a.sock"
IPC_B="$RUN_TMP/nw-b.sock"
QNAME="demo.networkwire.local"

"$PY" "$DEMO_DIR/dns_responder.py" 127.0.0.1 "$DNS_PORT" "$QNAME" \
  >"$LOG_DIR/dns-responder.log" 2>&1 &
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

nw "$IPC_B" expose --name dns-out --driver udp-out --target "127.0.0.1:${DNS_PORT}" --json >"$LOG_DIR/expose.json"
nw "$IPC_A" dial "$ADDR_B" --json >"$LOG_DIR/dial.json"
LINK_JSON="$(nw "$IPC_A" link "${PEER_B}:dns-out" --local udp:127.0.0.1:0 --json)"
printf '%s\n' "$LINK_JSON" >"$LOG_DIR/link.json"
LOCAL="$(json_get "$LINK_JSON" 'd["local_endpoint"]')"
LOCAL_HOST="${LOCAL%:*}"
LOCAL_PORT="${LOCAL##*:}"

"$PY" - <<PY >"$LOG_DIR/dns-query.json"
import json, socket, struct, time

def encode_name(name: str) -> bytes:
    out = bytearray()
    for label in name.rstrip(".").split("."):
        raw = label.encode("ascii")
        out.append(len(raw)); out.extend(raw)
    out.append(0)
    return bytes(out)

qname = "$QNAME"
query = struct.pack("!HHHHHH", 0x1234, 0x0100, 1, 0, 0, 0) + encode_name(qname) + struct.pack("!HH", 1, 1)
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.settimeout(3.0)
time.sleep(0.4)
t0 = time.perf_counter()
s.sendto(query, ("$LOCAL_HOST", int("$LOCAL_PORT")))
data, _ = s.recvfrom(4096)
rtt_ms = (time.perf_counter() - t0) * 1000
# answer RDATA starts after header+question; find last 4 bytes of A record naively
assert len(data) >= 16
ip = socket.inet_ntoa(data[-4:])
print(json.dumps({"qname": qname, "ip": ip, "rtt_ms": round(rtt_ms, 2), "bytes": len(data)}))
PY

IP="$(json_get "$(cat "$LOG_DIR/dns-query.json")" 'd["ip"]')"
RTT="$(json_get "$(cat "$LOG_DIR/dns-query.json")" 'd["rtt_ms"]')"
echo "dns_ip=$IP rtt_ms=$RTT"

RESULT=FAIL
[[ "$IP" == "127.0.0.1" ]] && RESULT=PASS
write_result \
  "result: $RESULT" \
  "qname: $QNAME" \
  "ip: $IP" \
  "rtt_ms: $RTT" \
  "local_udp: $LOCAL" \
  "claim: DNS A query round-trips via length-prefixed UDP splice (not raw LAN UDP)"

[[ "$RESULT" == "PASS" ]] || { cat "$LOG_DIR"/peer-*.log "$LOG_DIR/dns-responder.log"; exit 1; }
echo "OK — proof in $LOG_DIR"
