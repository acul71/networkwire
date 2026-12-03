#!/usr/bin/env python3
"""Minimal authoritative UDP DNS responder (A record only). Stdlib only."""

from __future__ import annotations

import socket
import struct
import sys


def encode_name(name: str) -> bytes:
    out = bytearray()
    for label in name.rstrip(".").split("."):
        raw = label.encode("ascii")
        out.append(len(raw))
        out.extend(raw)
    out.append(0)
    return bytes(out)


def parse_question(msg: bytes) -> tuple[str, int, int, int]:
    # skip header (12)
    i = 12
    labels: list[str] = []
    while True:
        if i >= len(msg):
            raise ValueError("truncated name")
        length = msg[i]
        if length == 0:
            i += 1
            break
        if length & 0xC0:
            raise ValueError("compressed qname unsupported in this demo")
        i += 1
        labels.append(msg[i : i + length].decode("ascii", "replace"))
        i += length
    qtype, qclass = struct.unpack("!HH", msg[i : i + 4])
    return ".".join(labels).lower(), qtype, qclass, i + 4


def build_a_response(query: bytes, qname: str, ip: str = "127.0.0.1") -> bytes:
    tid = query[:2]
    flags = struct.pack("!H", 0x8180)  # standard query response, no error
    counts = struct.pack("!HHHH", 1, 1, 0, 0)
    qname_wire = encode_name(qname)
    question = qname_wire + struct.pack("!HH", 1, 1)  # A IN
    # answer: pointer to qname at offset 12
    answer = (
        struct.pack("!H", 0xC00C)
        + struct.pack("!HHIH", 1, 1, 60, 4)
        + socket.inet_aton(ip)
    )
    return tid + flags + counts + question + answer


def main() -> None:
    host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 0
    expect = (sys.argv[3] if len(sys.argv) > 3 else "demo.networkwire.local").lower()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind((host, port))
    bound = sock.getsockname()[1]
    print(f"dns_responder bound 127.0.0.1:{bound} for {expect}", flush=True)
    while True:
        data, addr = sock.recvfrom(4096)
        try:
            qname, qtype, qclass, _ = parse_question(data)
        except Exception as err:  # noqa: BLE001
            print(f"parse error from {addr}: {err}", flush=True)
            continue
        if qtype == 1 and qclass == 1 and qname.rstrip(".") == expect.rstrip("."):
            resp = build_a_response(data, qname)
            sock.sendto(resp, addr)
            print(f"answered A {qname} -> 127.0.0.1 for {addr}", flush=True)
        else:
            # FORMERR-ish empty: still reply NXDOMAIN-ish with no answers
            tid = data[:2]
            sock.sendto(tid + struct.pack("!HHHHHH", 0x8183, 0, 0, 0, 0, 0), addr)


if __name__ == "__main__":
    main()
