"""Core NetworkWire node: expose, link, topology, connect ladder."""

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
from libp2p.pubsub.gossipsub import PROTOCOL_ID as GOSSIPSUB_PROTOCOL_ID
from libp2p.pubsub.gossipsub import GossipSub
from libp2p.pubsub.pubsub import Pubsub
from libp2p.relay.circuit_v2.config import RelayConfig, RelayRole
from libp2p.relay.circuit_v2.dcutr import DCUtRProtocol
from libp2p.relay.circuit_v2.discovery import RelayDiscovery
from libp2p.relay.circuit_v2.protocol import (
    PROTOCOL_ID as HOP_PROTOCOL_ID,
)
from libp2p.relay.circuit_v2.protocol import (
    STOP_PROTOCOL_ID,
    CircuitV2Protocol,
)
from libp2p.relay.circuit_v2.resources import RelayLimits
from libp2p.relay.circuit_v2.transport import CircuitV2Transport
from libp2p.tools.anyio_service import background_trio_service

from networkwire.allowlist import Allowlist
from networkwire.authz import (
    AuditLog,
    PortACL,
    TrustMode,
    TrustStore,
    sign_descriptor,
    verify_descriptor,
)
from networkwire.connect import AutoConnectTimers, ConnectMode, ResolvedConnect
from networkwire.drivers import stdio as stdio_driver
from networkwire.drivers import tun as tun_driver
from networkwire.drivers import udp as udp_driver
from networkwire.filters import FilterChain, build_filter
from networkwire.ports import ExposedPort, PortRegistry
from networkwire.protocols.data import (
    DATA_PROTOCOL,
    read_link_request,
    read_link_response,
    send_link_request,
    send_link_response,
)
from networkwire.scenes import Scene, SceneStore
from networkwire.splice import splice
from networkwire.topology import (
    TOPOLOGY_TOPIC,
    build_descriptor,
    decode_descriptor,
    encode_descriptor,
)

logger = logging.getLogger("networkwire.node")


class _NullAsyncCM:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


def _parse_host_port(target: str) -> tuple[str, int]:
    if target.startswith("["):
        raise ValueError("IPv6 targets not supported in MVP")
    host, _, port_s = target.rpartition(":")
    if not host or not port_s:
        raise ValueError(f"invalid target address: {target}")
    return host, int(port_s)


def _parse_local_bind(spec: str) -> tuple[str, str, int]:
    """Return (scheme, host, port) where scheme is tcp|udp."""
    scheme = "tcp"
    s = spec
    if spec.startswith("tcp:"):
        s = spec[4:]
    elif spec.startswith("udp:"):
        scheme = "udp"
        s = spec[4:]
    host, port = _parse_host_port(s)
    return scheme, host, port


@dataclass
class ActiveLink:
    link_id: str
    remote_peer: str
    remote_port: str
    local_host: str
    local_port: int
    status: str = "listening"
    local_scheme: str = "tcp"
    media_type: str = "tcp/stream"
    cancel_scope: trio.CancelScope | None = field(default=None, repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "link_id": self.link_id,
            "local_endpoint": f"{self.local_host}:{self.local_port}",
            "local_scheme": self.local_scheme,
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
    connect_mode: ConnectMode = ConnectMode.LAN
    relay_addrs: list[str] = field(default_factory=list)
    enable_dcutr: bool = True
    reserve_relay: bool = False
    dial_via_relay: bool = False
    topology_interval_secs: float = 10.0
    auto_timers: AutoConnectTimers = field(default_factory=AutoConnectTimers)
    audit_path: Path | None = None
    scenes_dir: Path = field(
        default_factory=lambda: Path.home() / ".config" / "networkwire" / "scenes"
    )
    sign_topology: bool = True
    trust_mode: TrustMode = TrustMode.OPEN
    trust_store_path: Path | None = None


class WireNode:
    def __init__(self, config: NodeConfig) -> None:
        self.config = config
        self.allowlist = Allowlist(config.allowlist)
        self.ports = PortRegistry()
        self._host = None
        self._nursery: trio.Nursery | None = None
        self._links: dict[str, ActiveLink] = {}
        self._known_peers: dict[str, list[str]] = {}
        self._remote_topology: dict[str, dict[str, Any]] = {}
        self._pubsub: Pubsub | None = None
        self._gossipsub: GossipSub | None = None
        self._ready = trio.Event()
        self._resolved = ResolvedConnect.resolve(
            config.connect_mode,
            config.enable_mdns,
            config.enable_dcutr,
            reserve_relay=config.reserve_relay,
            dial_via_relay=config.dial_via_relay,
            has_relays=bool(config.relay_addrs),
            timers=config.auto_timers,
        )
        self._dial_via_relay = self._resolved.dial_via_relay
        self._auto_relay_escalated: set[str] = set()
        self._circuit_transport: CircuitV2Transport | None = None
        self.port_acl = PortACL()
        self.audit = AuditLog(config.audit_path)
        self.scenes = SceneStore(config.scenes_dir)
        self._link_filters: dict[str, FilterChain] = {}
        self.trust_mode = config.trust_mode
        self.trust_store = TrustStore(config.trust_store_path)
        self._topology_version = 0
        self._topology_changed = trio.Event()
        if self.trust_mode is not TrustMode.OPEN and self.allowlist.open_mode:
            logger.warning(
                "trust_mode=%s but allowlist empty — refusing unknown peers "
                "still requires --allowlist (strict also needs --trust-store)",
                self.trust_mode.value,
            )

    def bump_topology(self) -> None:
        self._topology_version += 1
        old = self._topology_changed
        self._topology_changed = trio.Event()
        old.set()

    async def wait_topology_change(self, last_version: int) -> int:
        while self._topology_version <= last_version:
            await self._topology_changed.wait()
        return self._topology_version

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

    def _is_connected(self, peer: str) -> bool:
        assert self._host is not None
        try:
            return bool(self._host.get_network().connections.get(self._pid(peer)))
        except Exception:  # noqa: BLE001
            return False

    async def _ensure_connected(self, peer: str, via_relay: bool) -> None:
        assert self._host is not None
        if self._is_connected(peer):
            return
        if via_relay:
            if not self.config.relay_addrs:
                raise RuntimeError("dial_via_relay set but no relays configured")
            if self._circuit_transport is None:
                raise RuntimeError("circuit transport not initialized")
            relay = multiaddr.Multiaddr(self.config.relay_addrs[0])
            relay_str = str(relay).replace("/ip4/0.0.0.0/", "/ip4/127.0.0.1/")
            circuit = multiaddr.Multiaddr(f"{relay_str}/p2p-circuit/p2p/{peer}")
            logger.info("dialing peer via circuit transport circuit=%s", circuit)
            # host.connect() strips /p2p-circuit addrs; dial transport directly
            # then upgrade_outbound_connection registers the swarm conn.
            await self._circuit_transport.dial(circuit)
            self._remember_peer(peer, [str(circuit)])
            return
        # Prefer known multiaddrs
        for addr in self._known_peers.get(peer, []):
            try:
                await self._host.connect(info_from_p2p_addr(multiaddr.Multiaddr(addr)))
                return
            except Exception as err:  # noqa: BLE001
                logger.debug("direct dial failed addr=%s err=%s", addr, err)
        # Topology listen addrs
        topo = self._remote_topology.get(peer) or {}
        for addr in topo.get("listen_addrs") or []:
            try:
                full = addr if "/p2p/" in addr else f"{addr}/p2p/{peer}"
                await self._host.connect(info_from_p2p_addr(multiaddr.Multiaddr(full)))
                self._remember_peer(peer, [full])
                return
            except Exception as err:  # noqa: BLE001
                logger.debug("topo dial failed addr=%s err=%s", addr, err)
        raise RuntimeError(f"no usable address to dial peer {peer}")

    async def _publish_topology(self) -> None:
        if self._pubsub is None or self._host is None:
            return
        desc = build_descriptor(
            peer_id=self.peer_id,
            node_name=self.config.node_name,
            listen_addrs=self.listen_addrs(),
            ports=[p.to_dict() for p in self.ports.list_ports()],
            active_links=[lnk.to_dict() for lnk in self.list_links()],
        )
        if self.config.sign_topology and self._host is not None:
            try:
                desc = sign_descriptor(desc, self._host.get_private_key())
            except Exception as err:  # noqa: BLE001
                logger.warning("topology sign failed: %s", err)
        try:
            await self._pubsub.publish(TOPOLOGY_TOPIC, encode_descriptor(desc))
            logger.debug("published topology ports=%d", len(desc["ports"]))
            self.bump_topology()
        except Exception as err:  # noqa: BLE001
            logger.warning("topology publish failed: %s", err)

    async def _topology_loop(self) -> None:
        while True:
            await self._publish_topology()
            await trio.sleep(self.config.topology_interval_secs)

    def _accept_topology_peer(self, from_peer: str) -> bool:
        if self.trust_mode is TrustMode.OPEN:
            return self.allowlist.allows(from_peer)
        # allowlist + strict require allowlist membership when list is non-empty;
        # empty allowlist in these modes still denies nobody via Allowlist.open_mode —
        # operators must pass --allowlist for real denial.
        return self.allowlist.allows(from_peer)

    def _verify_topology_desc(self, from_peer: str, desc: dict[str, Any]) -> bool:
        if self.trust_mode is not TrustMode.STRICT:
            return True
        pub = self.trust_store.get(from_peer)
        if pub is None:
            self.audit.record("deny_topology", peer=from_peer, reason="no_pinned_key")
            return False
        if not verify_descriptor(desc, pub):
            self.audit.record(
                "deny_topology", peer=from_peer, reason="bad_or_missing_signature"
            )
            return False
        return True

    async def _topology_receive(self, subscription: Any) -> None:
        while True:
            try:
                message = await subscription.get()
            except Exception as err:  # noqa: BLE001
                logger.warning("topology subscription error: %s", err)
                await trio.sleep(1)
                continue
            try:
                from_peer = str(ID(message.from_id))
                if from_peer == self.peer_id:
                    continue
                if not self._accept_topology_peer(from_peer):
                    continue
                desc = decode_descriptor(message.data)
                if str(desc.get("peer_id")) != from_peer:
                    logger.warning(
                        "topology peer_id mismatch from=%s claimed=%s",
                        from_peer,
                        desc.get("peer_id"),
                    )
                    continue
                if not self._verify_topology_desc(from_peer, desc):
                    continue
                self._remote_topology[from_peer] = desc
                addrs = [str(a) for a in (desc.get("listen_addrs") or [])]
                self._remember_peer(from_peer, addrs)
                self.bump_topology()
                logger.info(
                    "topology from %s name=%s ports=%d",
                    from_peer,
                    desc.get("node_name"),
                    len(desc.get("ports") or []),
                )
            except Exception as err:  # noqa: BLE001
                logger.warning("bad topology message: %s", err)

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
            self._host.get_peerstore().add_addrs(peerinfo.peer_id, peerinfo.addrs, 120)
            if not self._is_connected(peer):
                await self._host.connect(peerinfo)
            logger.info("mdns discovered/connected peer=%s addrs=%s", peer, addrs)
            await self._publish_topology()
        except Exception as err:  # noqa: BLE001
            logger.warning("mdns handle failed peer=%s err=%s", peer, err)
            if (
                self._resolved.mode is ConnectMode.AUTO
                and self.config.relay_addrs
                and peer not in self._auto_relay_escalated
            ):
                self._auto_relay_escalated.add(peer)
                try:
                    await self._ensure_connected(peer, via_relay=True)
                except Exception as rerr:  # noqa: BLE001
                    logger.warning("auto relay escalate failed peer=%s: %s", peer, rerr)

    async def _auto_mdns_timer(self) -> None:
        if self._resolved.mode is not ConnectMode.AUTO:
            return
        await trio.sleep(self._resolved.timers.mdns_timeout_secs)
        if not self.config.relay_addrs:
            return
        self._dial_via_relay = True
        logger.info(
            "auto: mDNS window elapsed — subsequent dials prefer relay "
            "(DCUtR may upgrade)"
        )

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
            if not self.port_acl.permits(
                dst_port, remote, self.allowlist.allows(remote)
            ):
                reason = "acl"
                if self.port_acl.grant_expired(dst_port, remote):
                    reason = "grant_expired"
                    self.audit.record(
                        "grant_expired", peer=remote, port=dst_port
                    )
                self.audit.record("deny_link", peer=remote, port=dst_port, reason=reason)
                await send_link_response(stream, False, f"ACL denied port {dst_port}")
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
            if port.driver == "udp-out":
                host, port_n = _parse_host_port(port.target)
                await send_link_response(stream, True)
                self.audit.record("accept_link", peer=remote, port=dst_port)
                await udp_driver.serve_udp_out(host, port_n, stream)
            elif port.driver == "tun-out":
                try:
                    fd, iface = tun_driver.open_tun(port.target or "nw0")
                except Exception as err:  # noqa: BLE001
                    await send_link_response(stream, False, f"tun open failed: {err}")
                    await stream.close()
                    return
                await send_link_response(stream, True)
                self.audit.record("accept_link", peer=remote, port=dst_port, iface=iface)
                await tun_driver.splice_tun(fd, stream)
            elif port.driver == "stdio-out":
                try:
                    argv = stdio_driver.parse_argv(port.target)
                except Exception as err:  # noqa: BLE001
                    await send_link_response(
                        stream, False, f"stdio-out target invalid: {err}"
                    )
                    await stream.close()
                    return
                await send_link_response(stream, True)
                self.audit.record(
                    "accept_link", peer=remote, port=dst_port, driver="stdio-out"
                )
                await stdio_driver.serve_stdio_out(argv, stream)
            else:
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
                self.audit.record("accept_link", peer=remote, port=dst_port)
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
        if self._dial_via_relay and self.config.relay_addrs:
            await self._ensure_connected(peer, via_relay=True)
        else:
            await self._host.connect(info)
        self._remember_peer(peer, [addr])
        await self._publish_topology()
        return {"peer_id": peer, "multiaddr": addr, "status": "connected"}

    async def expose(
        self,
        name: str,
        *,
        driver: str,
        target: str,
        media_type: str | None = None,
        tags: list[str] | None = None,
    ) -> ExposedPort:
        if driver not in ("tun-out", "stdio-out"):
            _parse_host_port(target)
        if driver == "stdio-out":
            # validate argv early
            stdio_driver.parse_argv(target)
        port = self.ports.expose(
            name, driver=driver, target=target, media_type=media_type, tags=tags
        )
        self.audit.record("expose", port=name, driver=driver, target=target)
        await self._publish_topology()
        return port

    async def unexpose(self, name: str) -> bool:
        ok = self.ports.remove(name)
        if ok:
            await self._publish_topology()
        return ok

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
        await self._ensure_connected(remote_peer, via_relay=self._dial_via_relay)
        scheme, host, port = _parse_local_bind(local_bind)
        link_id = link_id or f"lnk-{uuid.uuid4().hex[:8]}"
        if link_id in self._links:
            raise ValueError(f"link_id already exists: {link_id}")

        media = "application/udp" if scheme == "udp" else "tcp/stream"
        # Prefer advertised remote media when known
        for hit in self.find_ports(name=remote_port, include_local=False):
            if hit.get("peer_id") == remote_peer and hit.get("media_type"):
                media = str(hit["media_type"])
                break
        else:
            # local cache of own knowledge after dial may still list ports empty;
            # udp links default to matching udp-out expose media (CLI default tcp/stream)
            if scheme == "udp":
                media = "tcp/stream"

        if scheme == "udp":
            sock = trio.socket.socket(trio.socket.AF_INET, trio.socket.SOCK_DGRAM)
            await sock.bind((host, port))
            bound_host, bound_port = sock.getsockname()[:2]
            active = ActiveLink(
                link_id=link_id,
                remote_peer=remote_peer,
                remote_port=remote_port,
                local_host=str(bound_host),
                local_port=int(bound_port),
                status="listening",
                local_scheme="udp",
                media_type=media,
            )
            self._links[link_id] = active
            self._nursery.start_soon(self._start_udp_link, active, sock)
        else:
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
                local_scheme="tcp",
                media_type=media,
            )
            self._links[link_id] = active
            self._nursery.start_soon(self._start_link_listener, active, listeners)

        self.audit.record(
            "link",
            link_id=link_id,
            remote_peer=remote_peer,
            remote_port=remote_port,
            local=f"{scheme}:{bound_host}:{bound_port}",
        )
        await self._publish_topology()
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
            await self._ensure_connected(link.remote_peer, via_relay=self._dial_via_relay)
            stream = await self._host.new_stream(
                self._pid(link.remote_peer), [DATA_PROTOCOL]
            )
            await send_link_request(
                stream,
                {
                    "link_id": link.link_id,
                    "src_port": "tcp-in:ephemeral",
                    "dst_port": link.remote_port,
                    "media_type": link.media_type or "tcp/stream",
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
            filt = self._link_filters.get(link.link_id)
            await splice(tcp, stream, filter_chain=filt)
        except Exception as err:  # noqa: BLE001
            logger.warning("link connection failed link_id=%s: %s", link.link_id, err)
            with trio.move_on_after(1):
                await tcp.aclose()
            if stream is not None:
                with trio.move_on_after(1):
                    await stream.close()

    async def _start_udp_link(
        self, link: ActiveLink, sock: trio.socket.SocketType
    ) -> None:
        """Client UDP: open one data stream and splice datagrams <-> length-prefixed."""
        assert self._host is not None
        stream: INetStream | None = None
        try:
            async with trio.open_nursery() as nursery:
                link.cancel_scope = nursery.cancel_scope
                await self._ensure_connected(
                    link.remote_peer, via_relay=self._dial_via_relay
                )
                stream = await self._host.new_stream(
                    self._pid(link.remote_peer), [DATA_PROTOCOL]
                )
                await send_link_request(
                    stream,
                    {
                        "link_id": link.link_id,
                        "src_port": "udp-in:ephemeral",
                        "dst_port": link.remote_port,
                        "media_type": link.media_type or "tcp/stream",
                    },
                )
                resp = await read_link_response(stream)
                if not resp.get("ok"):
                    err = resp.get("error", "remote rejected link")
                    logger.warning("remote udp link rejected: %s", err)
                    link.status = "closed"
                    return
                link.status = "connected"
                # First peer address sticky after first datagram; until then use
                # 127.0.0.1:0 placeholder — splice waits on recvfrom.
                peer_holder: list[tuple[str, int] | None] = [None]

                async def udp_to_p2p() -> None:
                    import struct

                    hdr = struct.Struct(">H")
                    try:
                        while True:
                            data, addr = await sock.recvfrom(65535)
                            peer_holder[0] = (addr[0], int(addr[1]))
                            await stream.write(hdr.pack(len(data)) + data)
                    except Exception:  # noqa: BLE001
                        pass
                    finally:
                        with trio.move_on_after(1):
                            await stream.close()

                async def p2p_to_udp() -> None:
                    import struct

                    hdr = struct.Struct(">H")

                    async def _read_exact(n: int) -> bytes:
                        buf = bytearray()
                        while len(buf) < n:
                            chunk = await stream.read(n - len(buf))
                            if not chunk:
                                raise EOFError("udp frame truncated")
                            buf.extend(chunk)
                        return bytes(buf)

                    try:
                        while True:
                            header = await _read_exact(2)
                            (length,) = hdr.unpack(header)
                            payload = await _read_exact(length) if length else b""
                            dest = peer_holder[0]
                            if dest is not None:
                                await sock.sendto(payload, dest)
                    except Exception:  # noqa: BLE001
                        pass

                nursery.start_soon(udp_to_p2p)
                nursery.start_soon(p2p_to_udp)
        finally:
            sock.close()
            cur = self._links.get(link.link_id)
            if cur is link:
                link.status = "closed"

    async def unlink(self, link_id: str) -> bool:
        link = self._links.pop(link_id, None)
        if link is None:
            return False
        if link.cancel_scope is not None:
            link.cancel_scope.cancel()
        link.status = "closed"
        await self._publish_topology()
        return True

    def list_links(self) -> list[ActiveLink]:
        return list(self._links.values())

    def list_peers(self) -> list[dict[str, Any]]:
        peers = set(self._known_peers) | set(self._remote_topology)
        out: list[dict[str, Any]] = []
        for peer in sorted(peers):
            topo = self._remote_topology.get(peer) or {}
            out.append(
                {
                    "peer_id": peer,
                    "node_name": topo.get("node_name"),
                    "addresses": list(self._known_peers.get(peer, [])),
                    "connected": self._is_connected(peer) if self._host else False,
                    "ports": list(topo.get("ports") or []),
                    "topology_ts": topo.get("timestamp"),
                }
            )
        return out

    def find_ports(
        self,
        *,
        media_type: str | None = None,
        tag: str | None = None,
        direction: str | None = None,
        name: str | None = None,
        include_local: bool = True,
    ) -> list[dict[str, Any]]:
        hits: list[dict[str, Any]] = []

        def _match(port: dict[str, Any], peer_id: str, node_name: str | None) -> None:
            if name and port.get("port_id") != name:
                return
            if media_type and port.get("media_type") != media_type:
                return
            if direction and port.get("direction") != direction:
                return
            if tag and tag not in (port.get("tags") or []):
                return
            hits.append(
                {
                    "peer_id": peer_id,
                    "node_name": node_name,
                    **port,
                }
            )

        if include_local and self._host is not None:
            for p in self.ports.list_ports():
                _match(p.to_dict(), self.peer_id, self.config.node_name)
        for peer, topo in self._remote_topology.items():
            for port in topo.get("ports") or []:
                if isinstance(port, dict):
                    _match(port, peer, topo.get("node_name"))
        return hits

    def info(self) -> dict[str, Any]:
        return {
            "peer_id": self.peer_id if self._host else None,
            "node_name": self.config.node_name,
            "listen_addrs": self.listen_addrs() if self._host else [],
            "connect_mode": self._resolved.mode.value,
            "trust_mode": self.trust_mode.value,
            "topology_version": self._topology_version,
            "dial_via_relay": self._dial_via_relay,
            "relays": list(self.config.relay_addrs),
            "allowlist_open": self.allowlist.open_mode,
            "allowlist": self.allowlist.as_list(),
            "port_acl": self.port_acl.to_dict(),
            "ports": [p.to_dict() for p in self.ports.list_ports()],
            "links": [lnk.to_dict() for lnk in self.list_links()],
            "remote_peers": len(self._remote_topology),
            "filters": {k: len(v.filters) for k, v in self._link_filters.items()},
        }

    async def insert_filter(
        self,
        link_id: str,
        kind: str,
        *,
        path: str | None = None,
        bytes_per_sec: float = 0,
        drop_rate: float = 0,
        delay_ms: float = 0,
        max_bytes: int = 0,
    ) -> dict[str, Any]:
        if link_id not in self._links:
            raise KeyError(f"unknown link_id: {link_id}")
        chain = self._link_filters.setdefault(link_id, FilterChain())

        def _on_trip() -> None:
            self.audit.record(
                "filter_max_bytes", link_id=link_id, max_bytes=max_bytes
            )

        filt = build_filter(
            kind,
            path=path,
            bytes_per_sec=bytes_per_sec,
            drop_rate=drop_rate,
            delay_ms=delay_ms,
            max_bytes=max_bytes,
            on_trip=_on_trip if kind in ("max-bytes", "max_bytes") else None,
        )
        chain.filters.append(filt)
        self.audit.record(
            "insert_filter",
            link_id=link_id,
            kind=kind,
            max_bytes=max_bytes or None,
        )
        return {
            "link_id": link_id,
            "filters": len(chain.filters),
            "kind": kind,
            "max_bytes": max_bytes or None,
        }

    async def clear_filters(self, link_id: str) -> bool:
        chain = self._link_filters.pop(link_id, None)
        if chain is None:
            return False
        chain.close()
        self.audit.record("clear_filters", link_id=link_id)
        return True

    def acl_set(self, port_id: str, peers: list[str]) -> dict[str, Any]:
        self.port_acl.set_peers(port_id, set(peers))
        self.audit.record("acl_set", port=port_id, peers=peers)
        self.bump_topology()
        return {"port_id": port_id, "peers": sorted(peers)}

    def grant(
        self, port_id: str, peer_id: str, *, ttl_secs: float | None = None
    ) -> dict[str, Any]:
        result = self.port_acl.grant(port_id, peer_id, ttl_secs=ttl_secs)
        self.audit.record(
            "grant",
            port=port_id,
            peer=peer_id,
            ttl_secs=ttl_secs,
            exp_unix=result.get("exp_unix"),
        )
        self.bump_topology()
        return result

    def scene_save(self, name: str) -> dict[str, Any]:
        scene = Scene(
            name=name,
            exposes=[p.to_dict() for p in self.ports.list_ports()],
            links=[
                {
                    "remote_peer": lnk.remote_peer,
                    "remote_port": lnk.remote_port,
                    "local": f"tcp:{lnk.local_host}:{lnk.local_port}",
                }
                for lnk in self.list_links()
            ],
        )
        path = self.scenes.save(scene)
        self.audit.record("scene_save", name=name, path=str(path))
        return scene.to_dict()

    async def scene_load(self, name: str) -> dict[str, Any]:
        scene = self.scenes.load(name)
        for ex in scene.exposes:
            await self.expose(
                str(ex["port_id"]),
                driver=str(ex.get("driver") or "tcp-out"),
                target=str(ex["target"]),
                media_type=str(ex.get("media_type") or "tcp/stream"),
                tags=list(ex.get("tags") or []),
            )
        for lnk in scene.links:
            await self.link(
                str(lnk["remote_peer"]),
                str(lnk["remote_port"]),
                local_bind=str(lnk.get("local") or "tcp:127.0.0.1:0"),
            )
        self.audit.record("scene_load", name=name)
        return scene.to_dict()

    async def _setup_pubsub(self, host: Any, nursery: trio.Nursery) -> None:
        gossipsub = GossipSub(
            protocols=[GOSSIPSUB_PROTOCOL_ID],
            degree=3,
            degree_low=2,
            degree_high=4,
            direct_peers=None,
            time_to_live=60,
            gossip_window=2,
            gossip_history=5,
            heartbeat_initial_delay=1.0,
            heartbeat_interval=3,
        )
        pubsub = Pubsub(host, gossipsub)
        self._pubsub = pubsub
        # Caller must enter background services; we store objects for that.
        self._gossipsub = gossipsub

    async def _after_pubsub_ready(self, nursery: trio.Nursery) -> None:
        assert self._pubsub is not None
        await self._pubsub.wait_until_ready()
        sub = await self._pubsub.subscribe(TOPOLOGY_TOPIC)
        nursery.start_soon(self._topology_receive, sub)
        nursery.start_soon(self._topology_loop)
        nursery.start_soon(self._auto_mdns_timer)
        await self._publish_topology()

    async def run(self) -> None:
        cfg = self.config
        resolved = self._resolved
        cfg.key_dir.mkdir(parents=True, exist_ok=True)
        store = FileSystemKeyStore(cfg.key_dir)
        listen = multiaddr.Multiaddr(cfg.listen)

        logger.info(
            "connect strategy mode=%s mdns=%s dcutr=%s reserve=%s dial_via_relay=%s",
            resolved.mode.value,
            resolved.enable_mdns,
            resolved.enable_dcutr,
            resolved.reserve_relay,
            resolved.dial_via_relay,
        )

        host = new_host(
            keystore=store,
            identity_name=cfg.identity_name,
            enable_mDNS=resolved.enable_mdns,
        )
        self._host = host

        need_relay_stack = bool(cfg.relay_addrs) or resolved.mode in (
            ConnectMode.RELAY,
            ConnectMode.AUTO,
        )

        async with host.run(listen_addrs=[listen]), trio.open_nursery() as nursery:
            self._nursery = nursery
            nursery.start_soon(host.get_peerstore().start_cleanup_task, 60)
            host.set_stream_handler(DATA_PROTOCOL, self._handle_data_stream)

            def _mdns_handler(pi: PeerInfo) -> None:
                nursery.start_soon(self._on_mdns, pi)

            if resolved.enable_mdns:
                peerDiscovery.register_peer_discovered_handler(_mdns_handler)

            await self._setup_pubsub(host, nursery)
            assert self._pubsub is not None and self._gossipsub is not None

            async with background_trio_service(self._pubsub):
                async with background_trio_service(self._gossipsub):
                    if need_relay_stack and cfg.relay_addrs:
                        await self._run_with_relay_client(host, nursery)
                    else:
                        await self._after_pubsub_ready(nursery)
                        logger.info("peer_id=%s", self.peer_id)
                        for addr in host.get_addrs():
                            logger.info("listening %s", addr)
                        if self.allowlist.open_mode:
                            logger.warning(
                                "allowlist empty — allowing all peers (dev only)"
                            )
                        self._ready.set()
                        await trio.sleep_forever()

    async def _run_with_relay_client(self, host: Any, nursery: trio.Nursery) -> None:
        cfg = self.config
        resolved = self._resolved
        limits = RelayLimits(
            duration=30 * 60,
            data=64 << 20,
            max_circuit_conns=16,
            max_reservations=128,
        )
        relay_config = RelayConfig(
            roles=RelayRole.STOP | RelayRole.CLIENT,
            limits=limits,
        )
        circuit_proto = CircuitV2Protocol(host, limits=limits, allow_hop=False)
        dcutr = DCUtRProtocol(host) if resolved.enable_dcutr else None
        host.set_stream_handler(HOP_PROTOCOL_ID, circuit_proto._handle_hop_stream)
        host.set_stream_handler(STOP_PROTOCOL_ID, circuit_proto._handle_stop_stream)

        async with background_trio_service(circuit_proto):
            transport = CircuitV2Transport(host, circuit_proto, relay_config)
            self._circuit_transport = transport
            discovery = RelayDiscovery(
                host,
                auto_reserve=resolved.reserve_relay and bool(cfg.relay_addrs),
            )
            transport.discovery = discovery
            async with background_trio_service(discovery):
                dcutr_cm = (
                    background_trio_service(dcutr)
                    if dcutr is not None
                    else _NullAsyncCM()
                )
                async with dcutr_cm:
                    for ra in cfg.relay_addrs:
                        try:
                            info = info_from_p2p_addr(multiaddr.Multiaddr(ra))
                            logger.info("dialing relay %s", ra)
                            await host.connect(info)
                            if resolved.reserve_relay:
                                await discovery._add_relay(info.peer_id)
                                relay_info = discovery._discovered_relays.get(
                                    info.peer_id
                                )
                                ok = bool(relay_info and relay_info.has_reservation)
                                if not ok:
                                    ok = await discovery.make_reservation(info.peer_id)
                                if ok:
                                    logger.info(
                                        "relay reservation accepted relay_peer_id=%s",
                                        info.peer_id,
                                    )
                                else:
                                    logger.error(
                                        "relay reservation failed relay_peer_id=%s",
                                        info.peer_id,
                                    )
                        except Exception as err:  # noqa: BLE001
                            logger.warning("relay dial failed %s: %s", ra, err)

                    await self._after_pubsub_ready(nursery)
                    logger.info("peer_id=%s", self.peer_id)
                    for addr in host.get_addrs():
                        logger.info("listening %s", addr)
                    if self.allowlist.open_mode:
                        logger.warning(
                            "allowlist empty — allowing all peers (dev only)"
                        )
                    self._ready.set()
                    await trio.sleep_forever()
