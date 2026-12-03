"""SP6 demo probe: EmbeddableNode + asyncio bridge."""

from __future__ import annotations

import asyncio
import json
import sys

import trio

from networkwire.asyncio_bridge import AsyncioWireNode
from networkwire.sdk import EmbeddableNode, paired_streams


async def _trio_main() -> dict:
    node = EmbeddableNode("demo-sdk")
    inp = node.add_input("in", media="application/json")
    out = node.add_output("out")
    a, b = paired_streams()
    out.subscribe(b)
    await out.broadcast_json({"hello": "sdk"})
    got = await a.read()
    return {
        "name": node.name,
        "inputs": list(node.inputs),
        "outputs": list(node.outputs),
        "inp_media": inp.media,
        "out_name": out.name,
        "broadcast": got.decode(),
    }


async def _asyncio_main() -> dict:
    bridge = AsyncioWireNode()
    node = await bridge.open_memory_ports("asyncio-demo")
    node.add_input("x")
    node.add_output("y")
    return {"bridge_name": node.name, "inputs": list(node.inputs), "outputs": list(node.outputs)}


def main() -> None:
    trio_result = trio.run(_trio_main)
    aio_result = asyncio.run(_asyncio_main())
    out = {"trio": trio_result, "asyncio_bridge": aio_result, "ok": True}
    assert "in" in trio_result["inputs"] and "out" in trio_result["outputs"]
    assert '"hello": "sdk"' in trio_result["broadcast"] or '"hello":"sdk"' in trio_result[
        "broadcast"
    ].replace(" ", "")
    assert aio_result["bridge_name"] == "asyncio-demo"
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    try:
        main()
    except Exception as err:  # noqa: BLE001
        print(json.dumps({"ok": False, "error": str(err)}), file=sys.stderr)
        raise
