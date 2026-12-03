"""networkwired entrypoint."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import trio

from networkwire.authz import TrustMode
from networkwire.connect import ConnectMode
from networkwire.ipc import serve_ipc
from networkwire.node import NodeConfig, WireNode
from networkwire.relay_server import run_relay_server


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="networkwired", description="NetworkWire daemon")
    p.add_argument(
        "--role",
        choices=("node", "relay"),
        default="node",
        help="node = patchbay daemon; relay = Circuit Relay v2 hop",
    )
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
    p.add_argument(
        "--connect-mode",
        default="lan",
        help="manual|lan|relay|auto (default lan)",
    )
    p.add_argument(
        "--relay",
        action="append",
        default=[],
        help="Relay multiaddr (repeatable)",
    )
    p.add_argument(
        "--reserve-relay",
        action="store_true",
        help="Reserve a circuit on configured relays (provider side)",
    )
    p.add_argument(
        "--dial-via-relay",
        action="store_true",
        help="Dial peers through /p2p-circuit (client side)",
    )
    p.add_argument("--no-dcutr", action="store_true")
    p.add_argument("--no-mdns", action="store_true")
    p.add_argument(
        "--ui-port",
        type=int,
        default=0,
        help="Serve SP8 patchbay UI on 127.0.0.1:PORT (0=disabled)",
    )
    p.add_argument(
        "--audit-log",
        type=Path,
        default=None,
        help="Append-only JSONL audit log path (SP9)",
    )
    p.add_argument(
        "--scenes-dir",
        type=Path,
        default=None,
        help="Directory for SP3 scene JSON files (default: ~/.config/networkwire/scenes)",
    )
    p.add_argument(
        "--trust-mode",
        default="open",
        help="open|allowlist|strict (default open = dev mesh)",
    )
    p.add_argument(
        "--trust-store",
        type=Path,
        default=None,
        help="JSON map peer_id→ed25519 pubkey hex (required for strict verify)",
    )
    p.add_argument("-v", "--verbose", action="store_true")
    return p.parse_args(argv)


async def _async_main(args: argparse.Namespace) -> None:
    if args.role == "relay":
        await run_relay_server(
            listen=args.listen,
            key_dir=args.key_dir,
            identity_name=args.identity_name or "relay",
        )
        return

    allow = {x.strip() for x in args.allowlist.split(",") if x.strip()}
    mode = ConnectMode.parse(args.connect_mode)
    enable_mdns = not args.no_mdns
    if mode is ConnectMode.LAN:
        enable_mdns = True
    if mode is ConnectMode.RELAY:
        enable_mdns = False
    if args.no_mdns:
        enable_mdns = False

    reserve = args.reserve_relay
    dial_via = args.dial_via_relay
    if mode is ConnectMode.RELAY and args.relay:
        reserve = True
        dial_via = True
    if mode is ConnectMode.AUTO and args.relay:
        reserve = True
        # dial_via starts false; auto timer escalates

    trust = TrustMode.parse(args.trust_mode)
    cfg = NodeConfig(
        listen=args.listen,
        key_dir=args.key_dir,
        identity_name=args.identity_name,
        enable_mdns=enable_mdns,
        allowlist=allow,
        node_name=args.node_name,
        connect_mode=mode,
        relay_addrs=list(args.relay),
        enable_dcutr=not args.no_dcutr,
        reserve_relay=reserve,
        dial_via_relay=dial_via,
        audit_path=args.audit_log,
        trust_mode=trust,
        trust_store_path=args.trust_store,
    )
    if args.scenes_dir is not None:
        cfg.scenes_dir = args.scenes_dir
    if trust is TrustMode.STRICT and args.trust_store is None:
        logging.getLogger("networkwire.daemon").warning(
            "trust-mode=strict without --trust-store — all remote topology will be denied"
        )
    node = WireNode(cfg)

    async with trio.open_nursery() as nursery:
        nursery.start_soon(node.run)

        await node.ready.wait()
        print(f"peer_id={node.peer_id}", flush=True)
        try:
            pub_hex = node._host.get_public_key().to_bytes().hex()  # type: ignore[union-attr]
            print(f"pubkey={pub_hex}", flush=True)
        except Exception:  # noqa: BLE001
            pass
        for addr in node.listen_addrs():
            print(f"listen={addr}", flush=True)
        print(f"ipc={args.ipc}", flush=True)
        print(f"connect_mode={node._resolved.mode.value}", flush=True)
        print(f"trust_mode={node.trust_mode.value}", flush=True)

        if args.ui_port:
            from networkwire.ui.server import serve_ui

            nursery.start_soon(serve_ui, node, "127.0.0.1", args.ui_port)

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
