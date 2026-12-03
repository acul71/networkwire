#!/usr/bin/env python3
"""Line-oriented uppercase filter for stdio-out demos (stdlib only)."""

from __future__ import annotations

import sys


def main() -> None:
    # Unbuffered-ish line loop
    while True:
        line = sys.stdin.readline()
        if line == "":
            break
        sys.stdout.write(line.upper())
        sys.stdout.flush()


if __name__ == "__main__":
    main()
