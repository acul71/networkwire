#!/usr/bin/env bash
# Demo 07: EmbeddableNode + asyncio bridge (in-process, no daemon).
set -euo pipefail

DEMO_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=../_lib.sh
source "$DEMO_DIR/../_lib.sh"
demo_init "07-sdk-embed"

set +e
"$PY" "$DEMO_DIR/probe.py" >"$LOG_DIR/probe.json" 2>"$LOG_DIR/probe.err"
CODE=$?
set -e
cat "$LOG_DIR/probe.json" || true
if [[ -s "$LOG_DIR/probe.err" ]]; then cat "$LOG_DIR/probe.err"; fi

OK="False"
if [[ "$CODE" -eq 0 ]]; then
  OK="$(json_get "$(cat "$LOG_DIR/probe.json")" 'bool(d.get("ok"))')"
fi

RESULT="$([[ "$OK" == "True" ]] && echo PASS || echo FAIL)"
write_result \
  "result: $RESULT" \
  "probe_exit: $CODE" \
  "claim: EmbeddableNode ports + broadcast_json + AsyncioWireNode bridge"

[[ "$RESULT" == "PASS" ]] || exit 1
echo "OK — proof in $LOG_DIR"
