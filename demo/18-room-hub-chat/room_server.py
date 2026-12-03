#!/usr/bin/env python3
"""Line-oriented TCP chat room: broadcast each line to all other clients."""

from __future__ import annotations

import socket
import sys
import threading
from typing import Any


def main() -> None:
    host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((host, port))
    srv.listen(64)
    bound = srv.getsockname()[1]
    print(f"room_server listening 127.0.0.1:{bound}", flush=True)

    clients: list[socket.socket] = []
    lock = threading.Lock()

    def broadcast(data: bytes, sender: socket.socket) -> None:
        with lock:
            targets = [c for c in clients if c is not sender]
        dead: list[socket.socket] = []
        for c in targets:
            try:
                c.sendall(data)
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
        buf = b""
        try:
            while True:
                chunk = conn.recv(4096)
                if not chunk:
                    break
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    msg = line + b"\n"
                    broadcast(msg, conn)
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
