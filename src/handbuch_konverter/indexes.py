"""Übersichtsdateien ('Landkarte') für Agenten und Menschen."""
from __future__ import annotations

import os
from collections import defaultdict
from importlib import resources
from pathlib import Path

from .manifest import Manifest, find_manifests
from .naming import device_dir, handbuecher_dir, index_filename, safe


def _cell(text) -> str:
    return " ".join(str(text).split()).replace("|", "\\|")


def _rel(target: Path, start: Path) -> str:
    return Path(os.path.relpath(target, start)).as_posix()


INDEX_KEYWORDS = 6  # Übersicht kompakt halten; alle Stichworte stehen im Frontmatter der Datei


def overview_path(vault: Path, device: str) -> Path:
    return device_dir(vault, device) / f"{safe(device)}_Uebersicht.md"


def build_version_index(m: Manifest, vdir: Path, vault: Path) -> str:
    meta = m.meta
    lines = [
        f"# {meta.device} – {meta.manual_type} ({meta.language}) {meta.version}", "",
        f"- **Hersteller:** {meta.manufacturer}",
        f"- **Status:** {meta.status}",
        f"- **Quelle:** {meta.source_pdf}",
        f"- **Erstellt:** {m.created_at}",
        f"- **Alle Versionen:** [{meta.device} Übersicht]({_rel(overview_path(vault, meta.device), vdir)})",
        "", "| Nr | Kapitel | Zusammenfassung | Stichworte | ~Tokens |", "|---|---|---|---|---|",
    ]
    for c in m.chapters:
        lines.append(f"| [{_cell(c['number'])}]({c['file']}) | {_cell(c['title'])} | {_cell(c.get('summary', ''))} "
                     f"| {_cell(', '.join(c.get('keywords', [])[:INDEX_KEYWORDS]))} | {c.get('tokens', '')} |")
    return "\n".join(lines) + "\n"


def _group(ms: list[tuple[Path, Manifest]]):
    groups: dict[tuple[str, str], list[tuple[Path, Manifest]]] = defaultdict(list)
    for p, m in ms:
        groups[(m.meta.manual_type, m.meta.language)].append((p, m))
    return dict(sorted(groups.items()))


def build_device_overview(device: str, ms: list[tuple[Path, Manifest]], ddir: Path) -> str:
    manufacturer = ms[-1][1].meta.manufacturer
    lines = [f"# {device} – Übersicht", "", f"Hersteller: {manufacturer}", ""]
    for (manual, lang), items in _group(ms).items():
        lines += [f"## {manual} ({lang})", "", "| Version | Status | Kapitel | Erstellt |", "|---|---|---|---|"]
        for p, m in sorted(items, key=lambda x: x[1].meta.version):
            idx = p.parent / index_filename(m.meta)
            lines.append(f"| [{_cell(m.meta.version)}]({_rel(idx, ddir)}) | {m.meta.status} | "
                         f"{len(m.chapters)} | {m.created_at} |")
        lines.append("")
    return "\n".join(lines)


def build_root_index(ms: list[tuple[Path, Manifest]], vault: Path) -> str:
    root = handbuecher_dir(vault)
    lines = ["# Handbücher – Gesamtübersicht", "",
             "Pro Gerät die vorhandenen Handbücher. Verlinkt ist jeweils der Index der aktiven Version.", ""]
    if not ms:
        return "\n".join(lines + ["Noch keine Handbücher vorhanden.", ""])
    by_device: dict[str, list] = defaultdict(list)
    for p, m in ms:
        by_device[m.meta.device].append((p, m))
    for device in sorted(by_device):
        items = by_device[device]
        lines += [f"## {device}", "", f"Hersteller: {items[-1][1].meta.manufacturer} · "
                  f"[Alle Versionen]({_rel(overview_path(vault, device), root)})", ""]
        for (manual, lang), group in _group(items).items():
            active = [(p, m) for p, m in group if m.meta.status == "Aktiv"]
            if active:
                refs = ", ".join(f"[{m.meta.version}]({_rel(p.parent / index_filename(m.meta), root)})"
                                 for p, m in sorted(active, key=lambda x: x[1].meta.version))
                lines.append(f"- **{manual} ({lang})** – aktiv: {refs}")
            else:
                lines.append(f"- **{manual} ({lang})** – keine aktive Version")
        lines.append("")
    return "\n".join(lines)


def agent_guide() -> str:
    return resources.files("handbuch_konverter").joinpath("templates/CLAUDE.md").read_text(encoding="utf-8")


def rebuild_all(vault: Path) -> None:
    vault = Path(vault)
    root = handbuecher_dir(vault)
    root.mkdir(parents=True, exist_ok=True)
    ms = find_manifests(vault)
    by_device: dict[str, list] = defaultdict(list)
    for p, m in ms:
        (p.parent / index_filename(m.meta)).write_text(build_version_index(m, p.parent, vault), encoding="utf-8")
        by_device[m.meta.device].append((p, m))
    for device, items in by_device.items():
        ov = overview_path(vault, device)
        ov.write_text(build_device_overview(device, items, ov.parent), encoding="utf-8")
    (root / "INDEX.md").write_text(build_root_index(ms, vault), encoding="utf-8")
    guide = agent_guide()
    for name in ("CLAUDE.md", "AGENTS.md"):
        (vault / name).write_text(guide, encoding="utf-8")
