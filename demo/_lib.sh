# Shared helpers for NetworkWire demos. Source from each demo's run.sh:
#   DEMO_DIR=...; source "$DEMO_DIR/../_lib.sh"
# shellcheck shell=bash

demo_init() {
  local name="$1"
  : "${DEMO_DIR:?DEMO_DIR must be set before sourcing helpers fully via demo_init}"
  ROOT="$(cd "$DEMO_DIR/../.." && pwd)"
  cd "$ROOT"
  PY="${ROOT}/.venv/bin/python"
  if [[ ! -x "$PY" ]]; then
    echo "missing $PY — run: uv sync" >&2
    exit 1
  fi
  STAMP="$(date -u +%Y%m%d-%H%M%S)"
  LOG_DIR="$DEMO_DIR/logs/$STAMP"
  mkdir -p "$LOG_DIR"
  RUN_TMP="$(mktemp -d)"
  KEEP="${KEEP:-0}"
  DEMO_NAME="$name"

  free_port() {
    "$PY" -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()'
  }

  nw() {
    "$PY" -m networkwire.cli --ipc "$1" "${@:2}"
  }

  json_get() {
    # json_get '<json>' 'python_expr_on_obj_as_d'
    local raw="$1"
    local expr="$2"
    "$PY" -c "import json,sys; d=json.loads(sys.argv[1]); print($expr)" "$raw"
  }

  wait_ipc() {
    # wait_ipc sock1 [sock2 ...] -- pids...
    local socks=()
    local pids=()
    local mode=socks
    for a in "$@"; do
      if [[ "$a" == "--" ]]; then mode=pids; continue; fi
      if [[ "$mode" == socks ]]; then socks+=("$a"); else pids+=("$a"); fi
    done
    local i s p
    for i in $(seq 1 80); do
      local ok=1
      for s in "${socks[@]}"; do
        [[ -S "$s" ]] || ok=0
      done
      for p in "${pids[@]}"; do
        kill -0 "$p" 2>/dev/null || ok=0
      done
      [[ "$ok" == 1 ]] && return 0
      sleep 0.1
    done
    return 1
  }

  write_result() {
    # write_result KEY=VAL ...
    {
      echo "demo: $DEMO_NAME"
      echo "stamp: $STAMP"
      for kv in "$@"; do
        echo "$kv"
      done
    } | tee "$LOG_DIR/RESULT.txt"
  }

  demo_cleanup() {
    local code=$?
    # Close process-substitution tee so it exits; then reap jobs.
    exec >>"$LOG_DIR/console.log" 2>&1 || true
    if [[ "$KEEP" != "1" ]]; then
      kill $(jobs -p) 2>/dev/null || true
      # bounded reap — never block forever on stray tee/http.server
      for _ in 1 2 3 4 5; do
        jobs -rp >/dev/null 2>&1 || break
        kill $(jobs -rp) 2>/dev/null || true
        sleep 0.2
      done
      wait 2>/dev/null || true
      rm -rf "$RUN_TMP"
    fi
    exit "$code"
  }
  trap demo_cleanup EXIT INT TERM

  # Live console + log file (cleanup closes this pipe)
  exec > >(tee -a "$LOG_DIR/console.log") 2>&1
  echo "=== demo/$DEMO_NAME  $STAMP ==="
  echo "repo=$ROOT"
  echo "log_dir=$LOG_DIR"
  echo "KEEP=$KEEP"
  echo
}

demo_keep_wait() {
  if [[ "$KEEP" == "1" ]]; then
    echo
    echo "KEEP=1 — processes still running. Press Ctrl-C to stop."
    trap 'kill $(jobs -p) 2>/dev/null || true; rm -rf "$RUN_TMP"; exit 0' INT TERM
    wait
  fi
}
