from handbuch_konverter.check import check_version


def test_check_reports_broken_link_and_missing_description(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "a.png").write_bytes(b"x")
    (tmp_path / "assets" / "b.png").write_bytes(b"x")
    (tmp_path / "X_01_A.md").write_text(
        "---\nsummary: (Zusammenfassung fehlt)\n---\n[ok](X_02_B.md) [kaputt](X_09_Z.md)\n"
        "![Bild 1](assets/a.png)\n\n> **Bildbeschreibung:** gut\n\n| a | b |\n|---|---|\n", encoding="utf-8")
    (tmp_path / "X_02_B.md").write_text("---\nsummary: ok\n---\n![Bild 2](assets/b.png)\n" + "x" * 40000,
                                        encoding="utf-8")
    r = check_version(tmp_path, max_tokens=8000)
    assert r["files"] == 2
    assert r["broken_links"] == ["X_01_A.md → X_09_Z.md"]
    assert r["images"] == 2 and r["images_without_description"] == ["X_02_B.md: b.png"]
    assert r["tables"] == 1
    assert r["missing_summaries"] == ["X_01_A.md"]
    assert r["oversized"] == ["X_02_B.md"]
    assert r["largest_tokens"] >= 10000
