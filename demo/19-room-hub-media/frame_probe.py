#!/usr/bin/env python3
"""Barrier: N clients each send one framed blob; each must see N-1 foreign frames."""

from __future__ import annotations

import json
import socket
import struct
import sys
import threading
import time
from pathlib import Path

_HDR = struct.Struct("!I")


def _recv_exact(sock: socket.socket, n: int, deadline: float) -> bytes | None:
    buf = b""
    while len(buf) < n:
        if time.time() > deadline:
            return None
        sock.settimeout(max(0.05, min(1.0, deadline - time.time())))
        try:
            chunk = sock.recv(n - len(buf))
        except socket.timeout:
            continue
        if not chunk:
            return None
        buf += chunk
    return buf


def main() -> None:
    endpoints = json.loads(Path(sys.argv[1]).read_text())
    n = len(endpoints)
    need = n - 1
    timeout = float(sys.argv[2]) if len(sys.argv) > 2 else 20.0
    barrier = threading.Barrier(n)
    results: dict[int, set[bytes]] = {e["id"]: set() for e in endpoints}
    errors: list[str] = []
    lock = threading.Lock()

    def worker(ep: dict) -> None:
        cid = int(ep["id"])
        mine = f"F{cid:02d}".encode() + b"-" + (b"x" * 8)
        try:
            sock = socket.create_connection((ep["host"], int(ep["port"])), timeout=5)
            barrier.wait(timeout=30)
            time.sleep(0.05 * cid)
            sock.sendall(_HDR.pack(len(mine)) + mine)
            deadline = time.time() + timeout
            while time.time() < deadline and len(results[cid]) < need:
                hdr = _recv_exact(sock, 4, deadline)
                if hdr is None:
                    break
                (length,) = _HDR.unpack(hdr)
                payload = _recv_exact(sock, length, deadline) if length else b""
                if payload is None:
                    break
                if payload != mine:
                    with lock:
                        results[cid].add(payload)
            sock.close()
        except Exception as err:  # noqa: BLE001
            with lock:
                errors.append(f"c{cid}: {err}")

    threads = [threading.Thread(target=worker, args=(ep,)) for ep in endpoints]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=timeout + 40)

    summary = {str(k): [p.decode("latin1") for p in sorted(v)] for k, v in results.items()}
    ok = all(len(v) >= need for v in results.values()) and not errors
    out = {
        "ok": ok,
        "need_foreign": need,
        "seen_counts": {str(k): len(v) for k, v in results.items()},
        "seen": summary,
        "errors": errors,
        "clients": n,
    }
    print(json.dumps(out, indent=2))
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
