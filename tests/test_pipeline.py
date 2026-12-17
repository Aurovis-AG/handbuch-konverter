import json
from pathlib import Path

import pymupdf
import pytest

from handbuch_konverter import lock
from handbuch_konverter.llm import FakeLlm, LlmError
from handbuch_konverter.models import DocMeta
from handbuch_konverter.naming import version_dir
from handbuch_konverter.pipeline import Options, exists, run_conversion


class FakeConverter:
    """Gibt den Seitentext als Markdown zurück, plus ein Bild auf Seite mit 'BILD'."""

    def __init__(self, fail_on=None):
        self.calls, self.fail_on = [], fail_on

    def convert(self, pdf, assets_dir, image_prefix):
        with pymupdf.open(pdf) as d:
            text = "\n\n".join(p.get_text().strip() for p in d)
        self.calls.append(text.split("\n")[0])
        if self.fail_on and self.fail_on in text:
            raise RuntimeError("Docling-Absturz")
        md, images = text, []
        if "BILD" in text:
            assets_dir.mkdir(parents=True, exist_ok=True)
            img = assets_dir / f"{image_prefix}_fig_01.png"
            img.write_bytes(b"png")
            md += f"\n\n![Bild 1](assets/{img.name})\n"
            images.append(img)
        return md, images


class FailingLlm(FakeLlm):
    def __init__(self, fail_number):
        self.fail_number = fail_number

    def summarize(self, chapter, meta):
        if chapter.number == self.fail_number:
            raise LlmError("API weg")
        return super().summarize(chapter, meta)


def meta(version="v1.0", status="Aktiv"):
    return DocMeta("XP200", "Siemens", "Bedienungsanleitung", "DE", version, status, "hb.pdf")


TEXTS3 = ["1 Sicherheit siehe Kapitel 2", "Seite zwei", "2 Installation BILD", "Seite vier", "3 Wartung", "Ende"]
TOC3 = [[1, "1 Sicherheit", 1], [1, "2 Installation", 3], [1, "3 Wartung", 5]]


def chapter_files(vdir):
    return sorted(p.name for p in vdir.glob("*.md") if not p.name.endswith("_00_Index.md"))


def run(pdf, m, vault, work, conv=None, llm=None, **opts):
    return run_conversion(pdf, m, vault, Options(**opts), conv or FakeConverter(), llm or FakeLlm(),
                          work_root=work)


def test_end_to_end_layout(make_pdf, tmp_path):
    vault, work = tmp_path / "vault", tmp_path / "work"
    pdf = make_pdf(6, toc=TOC3, texts=TEXTS3)
    vdir = run(pdf, meta(), vault, work)
    assert vdir == version_dir(vault, meta())
    assert len(chapter_files(vdir)) == 3
    assert (vdir / "manifest.json").exists()
    assert (vdir / "assets").is_dir() and list((vdir / "assets").glob("*.png"))
    assert (vault / "Handbuecher" / "INDEX.md").exists() and (vault / "CLAUDE.md").exists()
    first = (vdir / chapter_files(vdir)[0]).read_text(encoding="utf-8")
    assert "](XP200_Bedienungsanleitung_DE_v1.0_02_Installation.md)" in first  # Querverweis
    second = (vdir / chapter_files(vdir)[1]).read_text(encoding="utf-8")
    assert "> **Bildbeschreibung:**" in second
    assert not (vault / "Handbuecher" / ".lock").exists()
    assert not any(work.iterdir())


def test_no_image_descriptions_when_disabled(make_pdf, tmp_path):
    vdir = run(make_pdf(6, toc=TOC3, texts=TEXTS3), meta(), tmp_path / "v", tmp_path / "w", describe_images=False)
    assert "Bildbeschreibung" not in "".join(p.read_text(encoding="utf-8") for p in vdir.glob("*.md"))


def test_no_outline_split_by_headings(make_pdf, tmp_path):
    texts = ["# 1 Sicherheit", "Text", "# 2 Betrieb", "Text"]
    vdir = run(make_pdf(4, texts=texts), meta(), tmp_path / "v", tmp_path / "w")
    assert [n.split("_")[4] for n in chapter_files(vdir)] == ["01", "02"]


def test_reconvert_replaces_only_that_version(make_pdf, tmp_path):
    vault, work = tmp_path / "vault", tmp_path / "work"
    run(make_pdf(6, toc=TOC3, texts=TEXTS3), meta("v1.0"), vault, work)
    v2 = run(make_pdf(6, toc=TOC3, texts=TEXTS3, name="b.pdf"), meta("v2.1"), vault, work)
    before_v2 = chapter_files(v2)
    toc2 = [[1, "1 Sicherheit", 1], [1, "2 Neu", 4]]
    v1 = run(make_pdf(6, toc=toc2, texts=TEXTS3, name="c.pdf"), meta("v1.0"), vault, work)
    assert len(chapter_files(v1)) == 2
    assert not any("Wartung" in n for n in chapter_files(v1))
    assert chapter_files(v2) == before_v2


def test_llm_failure_marks_and_continues(make_pdf, tmp_path):
    msgs = []
    vdir = run_conversion(make_pdf(6, toc=TOC3, texts=TEXTS3), meta(), tmp_path / "v", Options(),
                          FakeConverter(), FailingLlm("2"), progress=lambda p, m: msgs.append(m),
                          work_root=tmp_path / "w")
    text = (vdir / chapter_files(vdir)[1]).read_text(encoding="utf-8")
    assert "(Zusammenfassung fehlt)" in text
    assert any("Zusammenfassung" in m for m in msgs)
    assert len(chapter_files(vdir)) == 3


def test_resume_skips_done_chapters(make_pdf, tmp_path):
    pdf = make_pdf(6, toc=TOC3, texts=TEXTS3)
    with pytest.raises(RuntimeError):
        run(pdf, meta(), tmp_path / "v", tmp_path / "w", conv=FakeConverter(fail_on="3 Wartung"))
    conv = FakeConverter()
    run(pdf, meta(), tmp_path / "v", tmp_path / "w", conv=conv)
    assert conv.calls == ["3 Wartung"]


def test_locked_vault_raises(make_pdf, tmp_path):
    vault = tmp_path / "vault"
    lock.acquire(vault)
    with pytest.raises(lock.LockedError) as e:
        run(make_pdf(6, toc=TOC3, texts=TEXTS3), meta(), vault, tmp_path / "w")
    assert "user" in e.value.info
    lock.release(vault)


def test_stale_lock_overridden(tmp_path):
    vault = tmp_path / "vault"
    lock.acquire(vault)
    f = vault / "Handbuecher" / ".lock"
    info = json.loads(f.read_text())
    info["started_at"] = "2000-01-01T00:00:00"
    f.write_text(json.dumps(info))
    lock.acquire(vault)
    lock.release(vault)


def test_exists(make_pdf, tmp_path):
    assert not exists(tmp_path / "v", meta())
    run(make_pdf(6, toc=TOC3, texts=TEXTS3), meta(), tmp_path / "v", tmp_path / "w")
    assert exists(tmp_path / "v", meta())


def test_failed_replace_keeps_old_version_and_no_orphans(make_pdf, tmp_path, monkeypatch):
    import shutil as sh
    from handbuch_konverter import pipeline
    from handbuch_konverter.inventory import inventory
    vault, work = tmp_path / "vault", tmp_path / "work"
    run(make_pdf(6, toc=TOC3, texts=TEXTS3), meta(), vault, work)
    real_copytree = sh.copytree

    def broken_copytree(src, dst, *a, **kw):
        real_copytree(src, dst, *a, **kw)
        raise OSError("Pfad zu lang")
    monkeypatch.setattr(pipeline.shutil, "copytree", broken_copytree)
    with pytest.raises(OSError):
        run(make_pdf(6, toc=[[1, "1 Neu", 1]], texts=TEXTS3, name="n.pdf"), meta(), vault, work)
    monkeypatch.undo()
    assert len(chapter_files(version_dir(vault, meta()))) == 3
    assert len(inventory(vault)) == 1
    assert not list(version_dir(vault, meta()).parent.glob("*.tmp"))


def test_orphan_tmp_folder_not_listed(make_pdf, tmp_path):
    from handbuch_konverter.inventory import inventory
    vault = tmp_path / "vault"
    vdir = run(make_pdf(6, toc=TOC3, texts=TEXTS3), meta(), vault, tmp_path / "w")
    import shutil as sh
    sh.copytree(vdir, vdir.with_name(vdir.name + ".tmp"))
    assert len(inventory(vault)) == 1


def test_failures_counted_and_logged(make_pdf, tmp_path):
    from handbuch_konverter.pipeline import last_report
    msgs = []
    run_conversion(make_pdf(6, toc=TOC3, texts=TEXTS3), meta(), tmp_path / "v", Options(), FakeConverter(),
                   FailingLlm("2"), progress=lambda p, m: msgs.append(m), work_root=tmp_path / "w")
    rep = last_report()
    assert rep.missing_summaries == ["2"] and rep.missing_images == []
    assert "1 Zusammenfassung" in msgs[-1]
    log_text = rep.log_file.read_text(encoding="utf-8")
    assert "Zusammenfassung für 2 fehlt" in log_text


def test_status_change_keeps_resume_state(make_pdf, tmp_path):
    pdf = make_pdf(6, toc=TOC3, texts=TEXTS3)
    with pytest.raises(RuntimeError):
        run(pdf, meta(status="Entwurf"), tmp_path / "v", tmp_path / "w", conv=FakeConverter(fail_on="3 Wartung"))
    conv = FakeConverter()
    run(pdf, meta(status="Aktiv"), tmp_path / "v", tmp_path / "w", conv=conv)
    assert conv.calls == ["3 Wartung"]


def _png(path, w, h):
    from PIL import Image
    Image.new("RGB", (w, h), "white").save(path)


def test_worth_describing_skips_icons(tmp_path):
    from handbuch_konverter.pipeline import worth_describing
    _png(tmp_path / "icon.png", 60, 60)
    _png(tmp_path / "strip.png", 600, 150)
    _png(tmp_path / "square.png", 250, 250)  # knapp über der Seitenlänge, aber zu wenig Fläche
    _png(tmp_path / "shot.png", 800, 500)
    (tmp_path / "kaputt.png").write_bytes(b"png")
    assert [worth_describing(tmp_path / n, 200) for n in ("icon.png", "strip.png", "square.png", "shot.png", "kaputt.png")] \
        == [False, False, False, True, True]


class IconConverter(FakeConverter):
    def convert(self, pdf, assets_dir, image_prefix):
        md, images = super().convert(pdf, assets_dir, image_prefix)
        for img in images:
            _png(img, 40, 40)
        return md, images


def test_icons_get_no_description(make_pdf, tmp_path):
    vdir = run(make_pdf(6, toc=TOC3, texts=TEXTS3), meta(), tmp_path / "v", tmp_path / "w", conv=IconConverter())
    text = "".join(p.read_text(encoding="utf-8") for p in vdir.glob("*.md"))
    assert "![Bild 1](assets/" in text and "Bildbeschreibung" not in text


class CountingLlm(FakeLlm):
    def __init__(self):
        import threading
        self.lock, self.calls = threading.Lock(), 0

    def summarize(self, chapter, meta):
        with self.lock:
            self.calls += 1
        return super().summarize(chapter, meta)


def test_summaries_run_in_parallel_and_all_arrive(make_pdf, tmp_path):
    toc = [[1, f"{i} Kapitel {i}", i] for i in range(1, 13)]
    texts = [f"{i} Kapitel {i} Inhalt" for i in range(1, 13)]
    llm = CountingLlm()
    vdir = run(make_pdf(12, toc=toc, texts=texts), meta(), tmp_path / "v", tmp_path / "w", llm=llm, workers=4)
    m = json.loads((vdir / "manifest.json").read_text(encoding="utf-8"))
    assert llm.calls == 12
    assert [c["summary"] for c in m["chapters"]] == [f"Abschnitt {i} Kapitel {i}." for i in range(1, 13)]
