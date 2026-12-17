"""Bestand der vorhandenen Handbücher und Statusänderungen."""
from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from . import lock
from .indexes import rebuild_all
from .manifest import find_manifests
from .models import STATUSES, DocMeta

_STATUS_LINE = re.compile(r"^status: .*$", re.MULTILINE)


def inventory(vault: Path) -> list[dict]:
    rows = []
    for path, m in find_manifests(vault):
        meta = m.meta
        rows.append({"device": meta.device, "manufacturer": meta.manufacturer, "manual_type": meta.manual_type,
                     "language": meta.language, "version": meta.version, "status": meta.status,
                     "chapters": len(m.chapters), "created_at": m.created_at, "path": str(path.parent)})
    return sorted(rows, key=lambda r: (r["device"].lower(), r["manual_type"], r["language"], r["version"]))


def known_values(vault: Path) -> dict[str, list[str]]:
    ms = [m.meta for _, m in find_manifests(vault)]
    return {"devices": sorted({m.device for m in ms}, key=str.lower),
            "manufacturers": sorted({m.manufacturer for m in ms}, key=str.lower),
            "manual_types": sorted({m.manual_type for m in ms}, key=str.lower)}


def active_sibling(vault: Path, meta: DocMeta) -> DocMeta | None:
    for _, m in find_manifests(vault):
        o = m.meta
        if ((o.device, o.manual_type, o.language) == (meta.device, meta.manual_type, meta.language)
                and o.version != meta.version and o.status == "Aktiv"):
            return o
    return None


def change_status(vault: Path, key: tuple, new_status: str) -> None:
    if new_status not in STATUSES:
        raise ValueError(f"Unbekannter Status: {new_status}")
    matches = [(p, m) for p, m in find_manifests(vault) if m.meta.key == tuple(key)]
    if not matches:
        raise KeyError(f"Handbuch nicht gefunden: {key}")
    path, m = matches[0]
    lock.acquire(vault)
    try:
        m.meta = replace(m.meta, status=new_status)
        m.save(path)
        for c in m.chapters:
            f = path.parent / c["file"]
            if not f.exists():
                continue
            text = f.read_text(encoding="utf-8")
            if text.startswith("---\n"):
                end = text.index("\n---\n", 4)
                head = _STATUS_LINE.sub(f"status: {new_status}", text[:end], count=1)
                f.write_text(head + text[end:], encoding="utf-8")
        rebuild_all(vault)
    finally:
        lock.release(vault)
