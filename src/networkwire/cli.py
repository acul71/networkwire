"""nwctl — machine-readable control CLI."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import trio
import typer

from networkwire.ipc import ipc_call

app = typer.Typer(
    add_completion=False,
    no_args_is_help=True,
    help="NetworkWire control CLI (talks to local networkwired over Unix IPC).",
)


def _ipc_opt() -> Path:
    return Path.home() / ".config" / "networkwire" / "nw.sock"


def _out(data: Any, as_json: bool) -> None:
    if as_json:
        typer.echo(json.dumps(data, indent=2, sort_keys=True))
    else:
        typer.echo(json.dumps(data, indent=2, sort_keys=True))


def _run(ipc: Path, method: str, params: dict[str, Any] | None = None) -> Any:
    try:
        return trio.run(ipc_call, ipc, method, params)
    except Exception as err:  # noqa: BLE001
        typer.echo(json.dumps({"ok": False, "error": str(err)}), err=True)
        raise typer.Exit(1) from err


@app.callback()
def main(
    ctx: typer.Context,
    ipc: Path = typer.Option(
        None,
        "--ipc",
        help="Unix socket path for networkwired",
        show_default="~/.config/networkwire/nw.sock",
    ),
) -> None:
    ctx.ensure_object(dict)
    ctx.obj["ipc"] = ipc or _ipc_opt()


@app.command("info")
def info_cmd(
    ctx: typer.Context,
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """Show local daemon peer id, listen addrs, ports, links."""
    _out(_run(ctx.obj["ipc"], "info"), as_json)


@app.command("peers")
def peers_cmd(
    ctx: typer.Context,
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """List known peers."""
    _out(_run(ctx.obj["ipc"], "peers"), as_json)


@app.command("list-ports")
def list_ports_cmd(
    ctx: typer.Context,
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """List locally exposed ports."""
    _out(_run(ctx.obj["ipc"], "list_ports"), as_json)


@app.command("find-ports")
def find_ports_cmd(
    ctx: typer.Context,
    name: str | None = typer.Option(None, "--name"),
    media: str | None = typer.Option(None, "--media"),
    tag: str | None = typer.Option(None, "--tag"),
    direction: str | None = typer.Option(None, "--direction"),
    include_local: bool = typer.Option(True, "--include-local/--remote-only"),
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """Search local + GossipSub-advertised ports."""
    _out(
        _run(
            ctx.obj["ipc"],
            "find_ports",
            {
                "name": name,
                "media_type": media,
                "tag": tag,
                "direction": direction,
                "include_local": include_local,
            },
        ),
        as_json,
    )


@app.command("expose")
def expose_cmd(
    ctx: typer.Context,
    name: str = typer.Option(..., "--name", help="Port id advertised to peers"),
    driver: str = typer.Option("tcp-out", "--driver"),
    target: str = typer.Option(..., "--target", help="Local host:port"),
    media: str = typer.Option("tcp/stream", "--media"),
    tag: list[str] = typer.Option([], "--tag", help="Repeatable port tag"),
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """Expose a local TCP service as a named OUT port."""
    _out(
        _run(
            ctx.obj["ipc"],
            "expose",
            {
                "name": name,
                "driver": driver,
                "target": target,
                "media_type": media,
                "tags": list(tag),
            },
        ),
        as_json,
    )


@app.command("dial")
def dial_cmd(
    ctx: typer.Context,
    multiaddr: str = typer.Argument(..., help="Full multiaddr including /p2p/<peer>"),
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """Dial a peer multiaddr and remember it."""
    _out(_run(ctx.obj["ipc"], "dial", {"multiaddr": multiaddr}), as_json)


@app.command("link")
def link_cmd(
    ctx: typer.Context,
    target: str = typer.Argument(..., help="peer_id:port_id"),
    local: str = typer.Option(
        "tcp:127.0.0.1:0",
        "--local",
        help="Local tcp bind (host:port); port 0 = ephemeral",
    ),
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """Open a local TCP listener patched to a remote exposed port."""
    _out(
        _run(
            ctx.obj["ipc"],
            "link",
            {"target": target, "local": local},
        ),
        as_json,
    )


@app.command("unlink")
def unlink_cmd(
    ctx: typer.Context,
    link_id: str = typer.Argument(...),
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """Tear down a local link listener."""
    _out(_run(ctx.obj["ipc"], "unlink", {"link_id": link_id}), as_json)


@app.command("links")
def links_cmd(
    ctx: typer.Context,
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """List active local links."""
    _out(_run(ctx.obj["ipc"], "links"), as_json)


@app.command("tap")
def tap_cmd(
    ctx: typer.Context,
    link_id: str = typer.Argument(...),
    filter_type: str = typer.Option("tap", "--filter"),
    path: str | None = typer.Option(None, "--path"),
    bytes_per_sec: float = typer.Option(0, "--bytes-per-sec"),
    drop_rate: float = typer.Option(0, "--drop-rate"),
    delay_ms: float = typer.Option(0, "--delay-ms"),
    max_bytes: int = typer.Option(0, "--max-bytes", help="Cap for max-bytes filter"),
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """Insert an inline filter on an active link (SP7 / SP7+)."""
    _out(
        _run(
            ctx.obj["ipc"],
            "tap",
            {
                "link_id": link_id,
                "filter": filter_type,
                "path": path,
                "bytes_per_sec": bytes_per_sec,
                "drop_rate": drop_rate,
                "delay_ms": delay_ms,
                "max_bytes": max_bytes,
            },
        ),
        as_json,
    )


@app.command("acl-set")
def acl_set_cmd(
    ctx: typer.Context,
    port_id: str = typer.Argument(...),
    peer: list[str] = typer.Option(..., "--peer"),
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """Restrict which peers may dial a local exposed port (SP9)."""
    _out(
        _run(ctx.obj["ipc"], "acl_set", {"port_id": port_id, "peers": list(peer)}),
        as_json,
    )


@app.command("grant")
def grant_cmd(
    ctx: typer.Context,
    port_id: str = typer.Argument(...),
    peer: str = typer.Option(..., "--peer", help="PeerID to grant"),
    ttl_secs: float | None = typer.Option(
        None, "--ttl", help="Optional grant lifetime in seconds"
    ),
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """Grant a peer access to a port, optionally with TTL (SP9+)."""
    _out(
        _run(
            ctx.obj["ipc"],
            "grant",
            {"port_id": port_id, "peer_id": peer, "ttl_secs": ttl_secs},
        ),
        as_json,
    )


@app.command("audit")
def audit_cmd(
    ctx: typer.Context,
    n: int = typer.Option(50, "--n"),
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """Show recent audit log entries (SP9)."""
    _out(_run(ctx.obj["ipc"], "audit", {"n": n}), as_json)


@app.command("scene-save")
def scene_save_cmd(
    ctx: typer.Context,
    name: str = typer.Argument(...),
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """Save current exposes/links as a named scene (SP3)."""
    _out(_run(ctx.obj["ipc"], "scene_save", {"name": name}), as_json)


@app.command("scene-load")
def scene_load_cmd(
    ctx: typer.Context,
    name: str = typer.Argument(...),
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """Load a scene (re-expose / re-link) (SP3)."""
    _out(_run(ctx.obj["ipc"], "scene_load", {"name": name}), as_json)


@app.command("scene-list")
def scene_list_cmd(
    ctx: typer.Context,
    as_json: bool = typer.Option(True, "--json/--no-json"),
) -> None:
    """List saved scenes (SP3)."""
    _out(_run(ctx.obj["ipc"], "scene_list"), as_json)


if __name__ == "__main__":
    app()
