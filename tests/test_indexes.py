import re
from pathlib import Path

from handbuch_konverter.indexes import build_root_index, rebuild_all
from handbuch_konverter.manifest import Manifest, find_manifests
from handbuch_konverter.models import DocMeta
from handbuch_konverter.naming import chapter_filename, index_filename, version_dir


def add(vault, manual, lang, version, status, chapters=2):
    meta = DocMeta("XP200", "Siemens", manual, lang, version, status, f"{manual}.pdf")
    vdir = version_dir(vault, meta)
    vdir.mkdir(parents=True)
    chs = []
    for i in range(1, chapters + 1):
        f = chapter_filename(meta, str(i), f"Kapitel {i}")
        (vdir / f).write_text("x", encoding="utf-8")
        chs.append({"number": str(i), "title": f"Kapitel {i}", "file": f, "summary": f"Zus | {i}",
                    "keywords": ["Filter", "E12"], "tokens": 100 * i, "source_pages": "1-2"})
    Manifest(meta, "2026-12-17", chs).save(vdir / "manifest.json")
    return meta


def links(md):
    return re.findall(r"\]\(([^)]+)\)", md)


def setup(tmp_path):
    add(tmp_path, "Bedienungsanleitung", "DE", "v1.0", "Archiviert")
    add(tmp_path, "Bedienungsanleitung", "DE", "v2.1", "Aktiv", chapters=3)
    add(tmp_path, "Serviceanleitung", "EN", "2026-03", "Aktiv")
    rebuild_all(tmp_path)


def test_manifest_roundtrip(tmp_path):
    meta = add(tmp_path, "Bedienungsanleitung", "DE", "v1.0", "Aktiv")
    [(path, m)] = find_manifests(tmp_path)
    assert m.meta == meta and len(m.chapters) == 2 and path.name == "manifest.json"


def test_root_index_lists_device_once_with_active_versions(tmp_path):
    setup(tmp_path)
    md = (tmp_path / "Handbuecher" / "INDEX.md").read_text(encoding="utf-8")
    assert md.count("## XP200") == 1
    assert "Bedienungsanleitung (DE)" in md and "Serviceanleitung (EN)" in md
    assert "v2.1" in md and "v1.0" not in md
    for l in links(md):
        assert (tmp_path / "Handbuecher" / l).exists(), l


def test_device_overview_shows_all_versions(tmp_path):
    setup(tmp_path)
    ov = tmp_path / "Handbuecher" / "XP200" / "XP200_Uebersicht.md"
    md = ov.read_text(encoding="utf-8")
    for v, s in (("v1.0", "Archiviert"), ("v2.1", "Aktiv"), ("2026-03", "Aktiv")):
        assert v in md
    assert "Archiviert" in md
    for l in links(md):
        assert (ov.parent / l).exists(), l


def test_version_index_rows_and_links(tmp_path):
    setup(tmp_path)
    meta = DocMeta("XP200", "Siemens", "Bedienungsanleitung", "DE", "v2.1", "Aktiv", "x")
    idx = version_dir(tmp_path, meta) / index_filename(meta)
    md = idx.read_text(encoding="utf-8")
    rows = [l for l in md.splitlines() if l.startswith("| [")]
    assert len(rows) == 3
    assert "Zus \\| 1" in md
    for l in links(md):
        assert (idx.parent / l).resolve().exists(), l


def test_agent_guides_written(tmp_path):
    setup(tmp_path)
    claude = (tmp_path / "CLAUDE.md").read_text(encoding="utf-8")
    assert "Handbuecher/INDEX.md" in claude and "Aktiv" in claude
    assert (tmp_path / "AGENTS.md").read_text(encoding="utf-8") == claude


def test_empty_vault_root_index(tmp_path):
    rebuild_all(tmp_path)
    assert "Noch keine Handbücher" in (tmp_path / "Handbuecher" / "INDEX.md").read_text(encoding="utf-8")
