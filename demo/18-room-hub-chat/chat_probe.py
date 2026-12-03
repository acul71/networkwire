#!/usr/bin/env python3
"""Barrier: N clients each send one line; each must see N-1 foreign lines."""

from __future__ import annotations

import json
import socket
import sys
import threading
import time
from pathlib import Path


def main() -> None:
    endpoints = json.loads(Path(sys.argv[1]).read_text())
    # [{"id": 1, "host": "...", "port": 123}, ...]
    n = len(endpoints)
    need = n - 1
    timeout = float(sys.argv[2]) if len(sys.argv) > 2 else 15.0
    barrier = threading.Barrier(n)
    results: dict[int, set[str]] = {e["id"]: set() for e in endpoints}
    errors: list[str] = []
    lock = threading.Lock()

    def worker(ep: dict) -> None:
        cid = int(ep["id"])
        try:
            sock = socket.create_connection((ep["host"], int(ep["port"])), timeout=5)
            sock.settimeout(1.0)
            barrier.wait(timeout=30)
            time.sleep(0.05 * cid)  # slight stagger
            msg = f"c{cid}: hello-from-{cid}\n".encode()
            sock.sendall(msg)
            deadline = time.time() + timeout
            buf = b""
            while time.time() < deadline and len(results[cid]) < need:
                try:
                    chunk = sock.recv(4096)
                    if not chunk:
                        time.sleep(0.05)
                        continue
                    buf += chunk
                except socket.timeout:
                    continue
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    text = line.decode("utf-8", "replace")
                    # foreign if starts with cX: and X != cid
                    if text.startswith("c") and ":" in text:
                        who = text.split(":", 1)[0]
                        if who != f"c{cid}":
                            with lock:
                                results[cid].add(who)
            sock.close()
        except Exception as err:  # noqa: BLE001
            with lock:
                errors.append(f"c{cid}: {err}")

    threads = [threading.Thread(target=worker, args=(ep,)) for ep in endpoints]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=timeout + 40)

    summary = {str(k): sorted(v) for k, v in results.items()}
    ok = all(len(v) >= need for v in results.values()) and not errors
    out = {
        "ok": ok,
        "need_foreign": need,
        "seen": summary,
        "errors": errors,
        "clients": n,
    }
    print(json.dumps(out, indent=2))
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
