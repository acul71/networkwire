"""Local port registry (tcp / udp / tun drivers)."""

from __future__ import annotations

from dataclasses import dataclass, field

SUPPORTED_OUT = {"tcp-out", "udp-out", "tun-out", "stdio-out"}
MEDIA_FOR_DRIVER = {
    "tcp-out": "tcp/stream",
    "udp-out": "udp/datagram",
    "tun-out": "ip/tun",
    # Same as tcp/stream so ephemeral tcp: links match without waiting for topology.
    "stdio-out": "tcp/stream",
}


@dataclass
class ExposedPort:
    port_id: str
    driver: str
    direction: str
    target: str
    media_type: str = "tcp/stream"
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "port_id": self.port_id,
            "driver": self.driver,
            "direction": self.direction,
            "target": self.target,
            "media_type": self.media_type,
            "tags": list(self.tags),
        }


class PortRegistry:
    def __init__(self) -> None:
        self._ports: dict[str, ExposedPort] = {}

    def expose(
        self,
        port_id: str,
        *,
        driver: str = "tcp-out",
        target: str,
        media_type: str | None = None,
        tags: list[str] | None = None,
    ) -> ExposedPort:
        if driver not in SUPPORTED_OUT:
            raise ValueError(f"unsupported driver for expose: {driver}")
        media = media_type or MEDIA_FOR_DRIVER.get(driver, "tcp/stream")
        port = ExposedPort(
            port_id=port_id,
            driver=driver,
            direction="out",
            target=target,
            media_type=media,
            tags=list(tags or []),
        )
        self._ports[port_id] = port
        return port

    def get(self, port_id: str) -> ExposedPort | None:
        return self._ports.get(port_id)

    def remove(self, port_id: str) -> bool:
        return self._ports.pop(port_id, None) is not None

    def list_ports(self) -> list[ExposedPort]:
        return list(self._ports.values())
