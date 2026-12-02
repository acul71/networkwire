"""Core NetworkWire node: expose, link, data-plane splice."""

from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import multiaddr
import trio
from libp2p import new_host
from libp2p.crypto.keystore import FileSystemKeyStore
from libp2p.discovery.events.peerDiscovery import peerDiscovery
from libp2p.network.stream.net_stream import INetStream
from libp2p.peer.id import ID
from libp2p.peer.peerinfo import PeerInfo, info_from_p2p_addr

from networkwire.allowlist import Allowlist
from networkwire.ports import ExposedPort, PortRegistry
from networkwire.protocols.data import (
    DATA_PROTOCOL,
    read_link_request,
    read_link_response,
    send_link_request,
    send_link_response,
)
from networkwire.splice import splice

logger = logging.getLogger("networkwire.node")


def _parse_host_port(target: str) -> tuple[str, int]:
    if target.startswith("["):
        raise ValueError("IPv6 targets not supported in MVP")
    host, _, port_s = target.rpartition(":")
    if not host or not port_s:
        raise ValueError(f"invalid target address: {target}")
    return host, int(port_s)


def _parse_local_bind(spec: str) -> tuple[str, int]:
    s = spec[4:] if spec.startswith("tcp:") else spec
    return _parse_host_port(s)


@dataclass
class ActiveLink:
    link_id: str
    remote_peer: str
    remote_port: str
    local_host: str
    local_port: int
    status: str = "listening"
    cancel_scope: trio.CancelScope | None = field(default=None, repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "link_id": self.link_id,
            "local_endpoint": f"{self.local_host}:{self.local_port}",
            "remote_peer": self.remote_peer,
            "remote_port": self.remote_port,
            "status": self.status,
        }


@dataclass
class NodeConfig:
    listen: str = "/ip4/0.0.0.0/tcp/0"
    key_dir: Path = field(
        default_factory=lambda: Path.home() / ".config" / "networkwire" / "keystore"
    )
    identity_name: str = "default"
    enable_mdns: bool = True
    allowlist: set[str] = field(default_factory=set)
    node_name: str = "networkwire"


class WireNode:
    def __init__(self, config: NodeConfig) -> None:
        self.config = config
        self.allowlist = Allowlist(config.allowlist)
        self.ports = PortRegistry()
        self._host = None
        self._nursery: trio.Nursery | None = None
        self._links: dict[str, ActiveLink] = {}
        self._known_peers: dict[str, list[str]] = {}
        self._ready = trio.Event()

    @property
    def peer_id(self) -> str:
        assert self._host is not None
        return str(self._host.get_id())

    @property
    def ready(self) -> trio.Event:
        return self._ready

    def listen_addrs(self) -> list[str]:
        assert self._host is not None
        return [str(a) for a in self._host.get_addrs()]

    def _pid(self, peer: str) -> ID:
        return ID.from_string(peer)

    def _remember_peer(self, peer_id: str, addrs: list[str] | None = None) -> None:
        cur = self._known_peers.setdefault(peer_id, [])
        for a in addrs or []:
            if a not in cur:
                cur.append(a)

    async def _on_mdns(self, peerinfo: PeerInfo) -> None:
        peer = str(peerinfo.peer_id)
        if peer == self.peer_id:
            return
        if not self.allowlist.allows(peer):
            return
        addrs = [str(a) for a in peerinfo.addrs]
        self._remember_peer(peer, addrs)
        assert self._host is not None
        try:
            self._host.get_peerstore().add_addrs(
                peerinfo.peer_id, peerinfo.addrs, 120
            )
            logger.info("mdns discovered peer=%s addrs=%s", peer, addrs)
        except Exception as err:  # noqa: BLE001
            logger.warning("mdns peerstore update failed: %s", err)

    async def _handle_data_stream(self, stream: INetStream) -> None:
        remote = str(stream.muxed_conn.peer_id)
        try:
            if not self.allowlist.allows(remote):
                await send_link_response(
                    stream, False, f"peer {remote} not allowlisted"
                )
                await stream.close()
                return
            req = await read_link_request(stream)
            dst_port = str(req.get("dst_port") or "")
            media = str(req.get("media_type") or "tcp/stream")
            port = self.ports.get(dst_port)
            if port is None:
                await send_link_response(stream, False, f"unknown port: {dst_port}")
                await stream.close()
                return
            if port.media_type != media:
                await send_link_response(
                    stream,
                    False,
                    f"media_type mismatch: have {port.media_type}, got {media}",
                )
                await stream.close()
                return
            host, port_n = _parse_host_port(port.target)
            try:
                tcp = await trio.open_tcp_stream(host, port_n)
            except OSError as err:
                await send_link_response(
                    stream, False, f"dial local target failed: {err}"
                )
                await stream.close()
                return
            await send_link_response(stream, True)
            logger.info(
                "data link accepted remote=%s port=%s -> %s",
                remote,
                dst_port,
                port.target,
            )
            await splice(tcp, stream)
        except Exception as err:  # noqa: BLE001
            logger.warning("data handler error from %s: %s", remote, err)
            with trio.move_on_after(1):
                await stream.close()

    async def dial_multiaddr(self, addr: str) -> dict[str, Any]:
        assert self._host is not None
        maddr = multiaddr.Multiaddr(addr)
        info = info_from_p2p_addr(maddr)
        peer = str(info.peer_id)
        if not self.allowlist.allows(peer):
            raise PermissionError(f"peer {peer} not allowlisted")
        await self._host.connect(info)
        self._remember_peer(peer, [addr])
        return {"peer_id": peer, "multiaddr": addr, "status": "connected"}

    async def expose(
        self,
        name: str,
        *,
        driver: str,
        target: str,
        media_type: str = "tcp/stream",
        tags: list[str] | None = None,
    ) -> ExposedPort:
        _parse_host_port(target)
        return self.ports.expose(
            name, driver=driver, target=target, media_type=media_type, tags=tags
        )

    async def link(
        self,
        remote_peer: str,
        remote_port: str,
        local_bind: str = "tcp:127.0.0.1:0",
        link_id: str | None = None,
    ) -> ActiveLink:
        assert self._host is not None and self._nursery is not None
        if not self.allowlist.allows(remote_peer):
            raise PermissionError(f"peer {remote_peer} not allowlisted")
        host, port = _parse_local_bind(local_bind)
        link_id = link_id or f"lnk-{uuid.uuid4().hex[:8]}"
        if link_id in self._links:
            raise ValueError(f"link_id already exists: {link_id}")

        listeners = await trio.open_tcp_listeners(port, host=host)
        sockname = listeners[0].socket.getsockname()
        bound_host, bound_port = sockname[0], sockname[1]

        active = ActiveLink(
            link_id=link_id,
            remote_peer=remote_peer,
            remote_port=remote_port,
            local_host=str(bound_host),
            local_port=int(bound_port),
            status="listening",
        )
        self._links[link_id] = active
        self._nursery.start_soon(self._start_link_listener, active, listeners)
        return active

    async def _start_link_listener(
        self, link: ActiveLink, listeners: list[trio.SocketListener]
    ) -> None:
        try:
            async with trio.open_nursery() as serve_nursery:
                link.cancel_scope = serve_nursery.cancel_scope
                link.status = "listening"

                async def _accept_loop(lst: trio.SocketListener) -> None:
                    while True:
                        tcp = await lst.accept()
                        serve_nursery.start_soon(
                            self._serve_one_connection, link, tcp
                        )

                for listener in listeners:
                    serve_nursery.start_soon(_accept_loop, listener)
        finally:
            for listener in listeners:
                with trio.move_on_after(1):
                    await listener.aclose()
            cur = self._links.get(link.link_id)
            if cur is link:
                link.status = "closed"

    async def _serve_one_connection(
        self, link: ActiveLink, tcp: trio.SocketStream
    ) -> None:
        assert self._host is not None
        stream: INetStream | None = None
        try:
            stream = await self._host.new_stream(
                self._pid(link.remote_peer), [DATA_PROTOCOL]
            )
            await send_link_request(
                stream,
                {
                    "link_id": link.link_id,
                    "src_port": "tcp-in:ephemeral",
                    "dst_port": link.remote_port,
                    "media_type": "tcp/stream",
                },
            )
            resp = await read_link_response(stream)
            if not resp.get("ok"):
                err = resp.get("error", "remote rejected link")
                logger.warning("remote link rejected: %s", err)
                await tcp.aclose()
                await stream.close()
                return
            link.status = "connected"
            await splice(tcp, stream)
        except Exception as err:  # noqa: BLE001
            logger.warning("link connection failed link_id=%s: %s", link.link_id, err)
            with trio.move_on_after(1):
                await tcp.aclose()
            if stream is not None:
                with trio.move_on_after(1):
                    await stream.close()

    async def unlink(self, link_id: str) -> bool:
        link = self._links.pop(link_id, None)
        if link is None:
            return False
        if link.cancel_scope is not None:
            link.cancel_scope.cancel()
        link.status = "closed"
        return True

    def list_links(self) -> list[ActiveLink]:
        return list(self._links.values())

    def list_peers(self) -> list[dict[str, Any]]:
        assert self._host is not None
        out: list[dict[str, Any]] = []
        for peer, addrs in self._known_peers.items():
            connected = False
            try:
                connected = bool(
                    self._host.get_network().connections.get(self._pid(peer))
                )
            except Exception:  # noqa: BLE001
                pass
            out.append(
                {
                    "peer_id": peer,
                    "addresses": list(addrs),
                    "connected": connected,
                }
            )
        return out

    def info(self) -> dict[str, Any]:
        return {
            "peer_id": self.peer_id if self._host else None,
            "node_name": self.config.node_name,
            "listen_addrs": self.listen_addrs() if self._host else [],
            "allowlist_open": self.allowlist.open_mode,
            "allowlist": self.allowlist.as_list(),
            "ports": [p.to_dict() for p in self.ports.list_ports()],
            "links": [lnk.to_dict() for lnk in self.list_links()],
        }

    async def run(self) -> None:
        cfg = self.config
        cfg.key_dir.mkdir(parents=True, exist_ok=True)
        store = FileSystemKeyStore(cfg.key_dir)
        listen = multiaddr.Multiaddr(cfg.listen)

        host = new_host(
            keystore=store,
            identity_name=cfg.identity_name,
            enable_mDNS=cfg.enable_mdns,
        )
        self._host = host

        async with host.run(listen_addrs=[listen]), trio.open_nursery() as nursery:
            self._nursery = nursery
            nursery.start_soon(host.get_peerstore().start_cleanup_task, 60)
            host.set_stream_handler(DATA_PROTOCOL, self._handle_data_stream)

            def _mdns_handler(pi: PeerInfo) -> None:
                nursery.start_soon(self._on_mdns, pi)

            if cfg.enable_mdns:
                peerDiscovery.register_peer_discovered_handler(_mdns_handler)

            logger.info("peer_id=%s", self.peer_id)
            for addr in host.get_addrs():
                logger.info("listening %s", addr)
            if self.allowlist.open_mode:
                logger.warning("allowlist empty — allowing all peers (dev only)")
            self._ready.set()
            await trio.sleep_forever()
