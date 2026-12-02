"""SP3 — Persistent patchbay scenes."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class Scene:
    name: str
    exposes: list[dict[str, Any]] = field(default_factory=list)
    links: list[dict[str, Any]] = field(default_factory=list)
    updated_at: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "exposes": list(self.exposes),
            "links": list(self.links),
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Scene:
        return cls(
            name=str(d["name"]),
            exposes=list(d.get("exposes") or []),
            links=list(d.get("links") or []),
            updated_at=float(d.get("updated_at") or time.time()),
        )


class SceneStore:
    def __init__(self, directory: Path) -> None:
        self.directory = directory
        self.directory.mkdir(parents=True, exist_ok=True)

    def _path(self, name: str) -> Path:
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in name)
        return self.directory / f"{safe}.json"

    def save(self, scene: Scene) -> Path:
        scene.updated_at = time.time()
        path = self._path(scene.name)
        path.write_text(json.dumps(scene.to_dict(), indent=2), encoding="utf-8")
        return path

    def load(self, name: str) -> Scene:
        path = self._path(name)
        if not path.exists():
            raise FileNotFoundError(f"scene not found: {name}")
        return Scene.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def list_scenes(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for path in sorted(self.directory.glob("*.json")):
            try:
                sc = Scene.from_dict(json.loads(path.read_text(encoding="utf-8")))
                out.append(
                    {
                        "name": sc.name,
                        "exposes": len(sc.exposes),
                        "links": len(sc.links),
                        "updated_at": sc.updated_at,
                    }
                )
            except Exception:  # noqa: BLE001
                continue
        return out

    def delete(self, name: str) -> bool:
        path = self._path(name)
        if path.exists():
            path.unlink()
            return True
        return False
