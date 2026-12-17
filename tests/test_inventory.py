import yaml

from handbuch_konverter.indexes import rebuild_all
from handbuch_konverter.inventory import active_sibling, change_status, inventory, known_values
from handbuch_konverter.manifest import Manifest
from handbuch_konverter.models import DocMeta
from handbuch_konverter.naming import version_dir
from handbuch_konverter.postprocess import render_chapter
from handbuch_konverter.models import Chapter


def add(vault, manual, lang, version, status, device="XP200"):
    meta = DocMeta(device, "Siemens", manual, lang, version, status, "a.pdf")
    vdir = version_dir(vault, meta)
    vdir.mkdir(parents=True)
    chs = [Chapter("1", "Sicherheit", "Text", (1, 2)), Chapter("2", "Betrieb", "Text", (3, 4))]
    entries = []
    for i, c in enumerate(chs):
        name = f"k{i}.md"
        (vdir / name).write_text(render_chapter(meta, chs, i, "2026-12-17"), encoding="utf-8")
        entries.append({"number": c.number, "title": c.title, "file": name, "summary": "", "keywords": [],
                        "tokens": 1, "source_pages": "1-2"})
    Manifest(meta, "2026-12-17", entries).save(vdir / "manifest.json")
    return meta


def setup(vault):
    a = add(vault, "Bedienungsanleitung", "DE", "v1.0", "Archiviert")
    b = add(vault, "Bedienungsanleitung", "DE", "v2.1", "Aktiv")
    c = add(vault, "Serviceanleitung", "EN", "2026-03", "Aktiv", device="AB-7")
    rebuild_all(vault)
    return a, b, c


def test_inventory_rows(tmp_path):
    setup(tmp_path)
    rows = inventory(tmp_path)
    assert [(r["device"], r["version"], r["status"], r["chapters"]) for r in rows] == [
        ("AB-7", "2026-03", "Aktiv", 2), ("XP200", "v1.0", "Archiviert", 2), ("XP200", "v2.1", "Aktiv", 2)]
    assert set(rows[0]) >= {"device", "manufacturer", "manual_type", "language", "version", "status",
                            "chapters", "created_at", "path"}


def test_inventory_empty(tmp_path):
    assert inventory(tmp_path) == []


def test_known_values(tmp_path):
    setup(tmp_path)
    kv = known_values(tmp_path)
    assert kv["devices"] == ["AB-7", "XP200"]
    assert kv["manual_types"] == ["Bedienungsanleitung", "Serviceanleitung"]
    assert kv["manufacturers"] == ["Siemens"]


def test_active_sibling(tmp_path):
    a, b, c = setup(tmp_path)
    new = DocMeta("XP200", "Siemens", "Bedienungsanleitung", "DE", "v3.0", "Aktiv", "x.pdf")
    assert active_sibling(tmp_path, new).version == "v2.1"
    assert active_sibling(tmp_path, b) is None  # sich selbst nicht
    other_lang = DocMeta("XP200", "Siemens", "Bedienungsanleitung", "EN", "v3.0", "Aktiv", "x.pdf")
    assert active_sibling(tmp_path, other_lang) is None


def test_change_status_updates_everything(tmp_path):
    a, b, c = setup(tmp_path)
    change_status(tmp_path, b.key, "Archiviert")
    vdir = version_dir(tmp_path, b)
    assert Manifest.load(vdir / "manifest.json").meta.status == "Archiviert"
    for f in ("k0.md", "k1.md"):
        fm = (vdir / f).read_text(encoding="utf-8").split("---\n")[1]
        assert yaml.safe_load(fm)["status"] == "Archiviert"
    root = (tmp_path / "Handbuecher" / "INDEX.md").read_text(encoding="utf-8")
    assert "keine aktive Version" in root
    assert not (tmp_path / "Handbuecher" / ".lock").exists()


def test_change_status_rejects_unknown(tmp_path):
    a, b, c = setup(tmp_path)
    import pytest
    with pytest.raises(ValueError):
        change_status(tmp_path, b.key, "Weg")
