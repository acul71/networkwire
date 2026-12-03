#!/usr/bin/env python3
"""SFU-shaped TCP hub: length-prefixed frames fan-out to all other clients."""

from __future__ import annotations

import socket
import struct
import sys
import threading
from typing import Any

_HDR = struct.Struct("!I")


def _recv_exact(conn: socket.socket, n: int) -> bytes | None:
    buf = b""
    while len(buf) < n:
        chunk = conn.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def main() -> None:
    host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(64)
    bound = srv.getsockname()[1]
    print(f"frame_hub listening 127.0.0.1:{bound}", flush=True)

    clients: list[socket.socket] = []
    lock = threading.Lock()

    def fanout(frame: bytes, sender: socket.socket) -> None:
        with lock:
            targets = [c for c in clients if c is not sender]
        dead: list[socket.socket] = []
        for c in targets:
            try:
                c.sendall(frame)
            except OSError:
                dead.append(c)
        if dead:
            with lock:
                for c in dead:
                    if c in clients:
                        clients.remove(c)
                    try:
                        c.close()
                    except OSError:
                        pass

    def handle(conn: socket.socket, addr: Any) -> None:
        with lock:
            clients.append(conn)
            n = len(clients)
        print(f"join {addr} connections={n}", flush=True)
        try:
            while True:
                hdr = _recv_exact(conn, 4)
                if hdr is None:
                    break
                (length,) = _HDR.unpack(hdr)
                if length > 1_000_000:
                    break
                payload = _recv_exact(conn, length) if length else b""
                if payload is None:
                    break
                fanout(hdr + payload, conn)
        except OSError:
            pass
        finally:
            with lock:
                if conn in clients:
                    clients.remove(conn)
                n = len(clients)
            print(f"leave {addr} connections={n}", flush=True)
            try:
                conn.close()
            except OSError:
                pass

    try:
        while True:
            conn, addr = srv.accept()
            threading.Thread(target=handle, args=(conn, addr), daemon=True).start()
    finally:
        srv.close()


if __name__ == "__main__":
    main()
