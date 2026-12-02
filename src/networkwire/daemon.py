"""networkwired entrypoint."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import trio

from networkwire.ipc import serve_ipc
from networkwire.node import NodeConfig, WireNode


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="networkwired", description="NetworkWire daemon")
    p.add_argument(
        "--ipc",
        type=Path,
        default=Path.home() / ".config" / "networkwire" / "nw.sock",
        help="Unix socket path for nwctl",
    )
    p.add_argument(
        "--listen",
        default="/ip4/0.0.0.0/tcp/0",
        help="libp2p listen multiaddr",
    )
    p.add_argument(
        "--key-dir",
        type=Path,
        default=Path.home() / ".config" / "networkwire" / "keystore",
        help="FileSystemKeyStore directory",
    )
    p.add_argument("--identity-name", default="default")
    p.add_argument("--node-name", default="networkwire")
    p.add_argument(
        "--allowlist",
        default="",
        help="Comma-separated PeerIDs (empty = allow all, dev only)",
    )
    p.add_argument("--no-mdns", action="store_true")
    p.add_argument("-v", "--verbose", action="store_true")
    return p.parse_args(argv)


async def _async_main(args: argparse.Namespace) -> None:
    allow = {x.strip() for x in args.allowlist.split(",") if x.strip()}
    cfg = NodeConfig(
        listen=args.listen,
        key_dir=args.key_dir,
        identity_name=args.identity_name,
        enable_mdns=not args.no_mdns,
        allowlist=allow,
        node_name=args.node_name,
    )
    node = WireNode(cfg)

    async with trio.open_nursery() as nursery:
        nursery.start_soon(node.run)

        await node.ready.wait()
        print(f"peer_id={node.peer_id}", flush=True)
        for addr in node.listen_addrs():
            print(f"listen={addr}", flush=True)
        print(f"ipc={args.ipc}", flush=True)

        await serve_ipc(node, args.ipc)


def main(argv: list[str] | None = None) -> None:
    args = _parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    logging.getLogger("multiaddr").setLevel(logging.WARNING)
    try:
        trio.run(_async_main, args)
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
