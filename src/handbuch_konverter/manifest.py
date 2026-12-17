"""Manifest pro Version: Metadaten, Status und Kapitelliste."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .models import DocMeta
from .naming import handbuecher_dir


@dataclass
class Manifest:
    meta: DocMeta
    created_at: str
    chapters: list[dict] = field(default_factory=list)

    def save(self, path: Path) -> None:
        data = {"meta": asdict(self.meta), "created_at": self.created_at, "chapters": self.chapters}
        Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> "Manifest":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(DocMeta(**data["meta"]), data["created_at"], data.get("chapters", []))


def find_manifests(vault: Path) -> list[tuple[Path, Manifest]]:
    found = []
    for path in sorted(handbuecher_dir(vault).glob("*/*/*/manifest.json")):
        if path.parent.name.endswith((".tmp", ".old")):
            continue
        try:
            found.append((path, Manifest.load(path)))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return found
