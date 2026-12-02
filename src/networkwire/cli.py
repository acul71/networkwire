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


@app.command("expose")
def expose_cmd(
    ctx: typer.Context,
    name: str = typer.Option(..., "--name", help="Port id advertised to peers"),
    driver: str = typer.Option("tcp-out", "--driver"),
    target: str = typer.Option(..., "--target", help="Local host:port"),
    media: str = typer.Option("tcp/stream", "--media"),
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


if __name__ == "__main__":
    app()
