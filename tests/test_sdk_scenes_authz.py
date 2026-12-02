"""Unit tests for SP3/SP6/SP9 helpers."""

from __future__ import annotations

from pathlib import Path

from libp2p.crypto.ed25519 import create_new_key_pair

from networkwire.authz import PortACL, sign_descriptor, verify_descriptor
from networkwire.scenes import Scene, SceneStore
from networkwire.sdk import EmbeddableNode


def test_port_acl() -> None:
    acl = PortACL()
    assert acl.permits("pg", "A", True)
    acl.set_peers("pg", {"B"})
    assert not acl.permits("pg", "A", True)
    assert acl.permits("pg", "B", True)
    assert not acl.permits("pg", "B", False)


def test_sign_verify_topology() -> None:
    kp = create_new_key_pair()
    desc = {"peer_id": "x", "ports": [], "node_name": "n", "timestamp": 1}
    signed = sign_descriptor(desc, kp.private_key)
    assert verify_descriptor(signed, kp.public_key)
    signed["ports"] = [{"tampered": True}]
    assert not verify_descriptor(signed, kp.public_key)


def test_scene_store(tmp_path: Path) -> None:
    store = SceneStore(tmp_path)
    sc = Scene(name="lab", exposes=[{"port_id": "a", "target": "127.0.0.1:1"}])
    store.save(sc)
    loaded = store.load("lab")
    assert loaded.exposes[0]["port_id"] == "a"
    assert store.list_scenes()[0]["name"] == "lab"


def test_embeddable_node_api() -> None:
    node = EmbeddableNode("t")
    inp = node.add_input("in", media="application/json")
    out = node.add_output("out")
    assert "in" in node.inputs
    assert inp.media == "application/json"
    assert out.name == "out"
