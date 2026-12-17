"""Gesamtablauf: PDF → Kapitel-Markdown im Vault (mit Zwischenständen und atomarem Export)."""
from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Callable

from . import lock
from .converter import PdfConverter
from .indexes import rebuild_all
from .llm import Llm, LlmError
from .manifest import Manifest
from .models import Chapter, DocMeta
from .naming import chapter_filename, prefix, version_dir
from .postprocess import insert_image_descriptions, link_cross_refs, merge_split_tables, render_chapter
from .sectioning import estimate_tokens, split_by_headings, split_by_size
from .splitter import read_chapters, split_pdf

log = logging.getLogger(__name__)
MISSING_SUMMARY = "(Zusammenfassung fehlt)"
Progress = Callable[[float, str], None]


@dataclass
class Options:
    describe_images: bool = True
    ocr: bool = False
    max_tokens: int = 8000
    min_image_px: int = 200  # kleinere Bilder (Icons, Symbole) bekommen keine Beschreibung
    workers: int = 6  # gleichzeitige KI-Aufrufe


@dataclass
class RunReport:
    missing_summaries: list[str] = field(default_factory=list)
    missing_images: list[str] = field(default_factory=list)
    log_file: Path | None = None

    @property
    def ok(self) -> bool:
        return not self.missing_summaries and not self.missing_images


_last: RunReport | None = None


def last_report() -> RunReport | None:
    """Bericht des letzten Laufs (fehlende Zusammenfassungen/Bildbeschreibungen, Logdatei)."""
    return _last


class _RunLog:
    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)

    def write(self, msg: str) -> None:
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(f"{datetime.now().isoformat(timespec='seconds')}  {msg}\n")


def default_work_root() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    return Path(base) / "HandbuchKonverter" / "work" if base else Path.home() / ".handbuch_konverter" / "work"


def exists(vault: Path, meta: DocMeta) -> bool:
    return (version_dir(vault, meta) / "manifest.json").exists()


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


class _Work:
    """Arbeitsordner mit Zwischenständen; erlaubt das Fortsetzen abgebrochener Läufe."""

    def __init__(self, root: Path, pdf: Path, meta: DocMeta, opts: Options):
        self.dir = root / prefix(meta)
        # Nur was die Docling-Ergebnisse beeinflusst: Status, Bilder-Option usw. dürfen sich ändern.
        fingerprint = {"pdf": _sha256(pdf), "ocr": opts.ocr}
        state_file = self.dir / "state.json"
        try:
            same = json.loads(state_file.read_text(encoding="utf-8")) == fingerprint
        except (OSError, ValueError):
            same = False
        if not same:
            shutil.rmtree(self.dir, ignore_errors=True)
            self.dir.mkdir(parents=True, exist_ok=True)
            state_file.write_text(json.dumps(fingerprint), encoding="utf-8")
        self.out = self.dir / "out"
        self.assets = self.out / "assets"
        self.cache_file = self.dir / "llm_cache.json"
        try:
            self.cache = json.loads(self.cache_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.cache = {}

    def cached(self, key: str):
        return self.cache.get(key)

    def store(self, key: str, value) -> None:
        self.cache[key] = value
        self.cache_file.write_text(json.dumps(self.cache, ensure_ascii=False), encoding="utf-8")


def _dedupe_numbers(chapters: list[Chapter]) -> None:
    seen: set[str] = set()
    for ch in chapters:
        n = ch.number
        while n in seen:
            n += "b"
        ch.number = n
        seen.add(n)


def worth_describing(image: Path, min_px: int) -> bool:
    """Icons, Symbole und schmale Streifen überspringen (Bildgrösse in Pixeln, Docling rendert 2-fach)."""
    try:
        from PIL import Image
        with Image.open(image) as im:
            w, h = im.size
    except Exception:  # noqa: BLE001 - unlesbar: lieber beschreiben als still auslassen
        return True
    return min(w, h) >= min_px and w * h >= 3 * min_px * min_px


def _parallel(items: list, fn: Callable, workers: int, on_done: Callable) -> None:
    """fn(item) parallel ausführen; on_done(k, item, result, error) läuft im aufrufenden Thread."""
    if not items:
        return
    with ThreadPoolExecutor(max_workers=max(1, workers)) as ex:
        futures = {ex.submit(fn, it): it for it in items}
        for k, fut in enumerate(as_completed(futures), 1):
            try:
                result, error = fut.result(), None
            except LlmError as e:
                result, error = None, e
            on_done(k, futures[fut], result, error)


def _image_names(md: str) -> list[str]:
    return sorted({l.split("](assets/")[1].split(")")[0] for l in md.splitlines() if "](assets/" in l})


def _image_context(md: str, name: str, width: int = 500) -> str:
    pos = md.find(name)
    return md[max(0, pos - width): pos + width] if pos >= 0 else ""


def run_conversion(pdf: Path, meta: DocMeta, vault: Path, opts: Options, converter: PdfConverter, llm: Llm,
                   progress: Progress = lambda p, m: None, work_root: Path | None = None) -> Path:
    global _last
    pdf, vault = Path(pdf), Path(vault)
    work_root = Path(work_root) if work_root else default_work_root()
    work = _Work(work_root, pdf, meta, opts)
    created_at = date.today().isoformat()
    report = RunReport(log_file=work_root.parent / "logs" / f"{date.today().isoformat()}_{prefix(meta)}.log")
    _last = report
    runlog = _RunLog(report.log_file)
    runlog.write(f"Start: {pdf.name} → {meta.key}")

    def warn(frac: float, msg: str) -> None:
        log.warning(msg)
        runlog.write("WARNUNG " + msg)
        progress(frac, "Warnung: " + msg)

    # 1. Kapitel bestimmen und PDF teilen
    specs, has_outline = read_chapters(pdf)
    progress(0.02, f"{len(specs)} {'Kapitel' if has_outline else 'Blöcke'} gefunden.")
    parts_dir = work.dir / "parts"
    parts = sorted(parts_dir.glob("teil_*.pdf")) if parts_dir.exists() else []
    if len(parts) != len(specs):
        parts = split_pdf(pdf, specs, parts_dir)

    # 2. Docling pro Teil (mit Zwischenstand)
    raw: list[str] = []
    for i, (spec, part) in enumerate(zip(specs, parts)):
        md_file = work.dir / "md" / f"teil_{i:03d}.md"
        if not md_file.exists():
            progress(0.05 + 0.6 * i / len(specs), f"Wandle {spec.number} {spec.title} um …")
            md, _ = converter.convert(part, work.assets, f"{prefix(meta)}_k{i:03d}")
            md_file.parent.mkdir(parents=True, exist_ok=True)
            md_file.write_text(md, encoding="utf-8")
        raw.append(merge_split_tables(md_file.read_text(encoding="utf-8")))

    # 3. Kapitel bilden und nach Grösse teilen
    if has_outline:
        base = [Chapter(s.number, s.title, md, (s.start_page, s.end_page)) for s, md in zip(specs, raw)]
    else:
        base = split_by_headings("\n\n".join(raw), (1, specs[-1].end_page))
    chapters = [c for ch in base for c in split_by_size(ch, opts.max_tokens)]
    _dedupe_numbers(chapters)

    # 4. Bildbeschreibungen und Zusammenfassungen (mehrere KI-Aufrufe gleichzeitig)
    if opts.describe_images:
        context: dict[str, str] = {}
        for ch in chapters:
            for name in _image_names(ch.markdown):
                context.setdefault(name, _image_context(ch.markdown, name))
        open_images = [n for n in context if work.cached(f"img:{n}") is None]
        todo = [n for n in open_images if worth_describing(work.assets / n, opts.min_image_px)]
        skipped = len(open_images) - len(todo)
        progress(0.65, f"Beschreibe {len(todo)} Bilder ({skipped} kleine Bilder/Icons übersprungen) …")

        def image_done(k, name, text, error):
            if error:
                warn(0.65, f"Bildbeschreibung {name} fehlt ({error}).")
                report.missing_images.append(name)
            else:
                work.store(f"img:{name}", text)
            progress(0.65 + 0.15 * k / len(todo), f"Bilder beschrieben: {k}/{len(todo)}")

        _parallel(todo, lambda n: llm.describe_image(work.assets / n, context[n], meta.language),
                  opts.workers, image_done)
        for ch in chapters:
            ch.markdown = insert_image_descriptions(
                ch.markdown, {n: work.cached(f"img:{n}") or "" for n in _image_names(ch.markdown)})

    def sum_key(ch: Chapter) -> str:
        return "sum:" + hashlib.sha256(f"{ch.number}\n{ch.title}\n{ch.markdown}".encode()).hexdigest()

    todo_ch = [ch for ch in chapters if work.cached(sum_key(ch)) is None]
    progress(0.8, f"Fasse {len(todo_ch)} Dateien zusammen …")

    def summary_done(k, ch, s, error):
        if error:
            warn(0.8, f"Zusammenfassung für {ch.number} fehlt ({error}).")
            report.missing_summaries.append(ch.number)
        else:
            work.store(sum_key(ch), {"summary": s.summary, "keywords": s.keywords})
        progress(0.8 + 0.15 * k / len(todo_ch), f"Zusammenfassungen: {k}/{len(todo_ch)}")

    _parallel(todo_ch, lambda ch: llm.summarize(ch, meta), opts.workers, summary_done)
    for ch in chapters:
        cached = work.cached(sum_key(ch)) or {"summary": MISSING_SUMMARY, "keywords": []}
        ch.summary, ch.keywords = cached["summary"], cached["keywords"]

    # 5. Querverweise, Rendern, Manifest
    number_to_file = {c.number: (chapter_filename(meta, c.number, c.title), c.title) for c in chapters}
    for ch in chapters:
        ch.markdown = link_cross_refs(ch.markdown, number_to_file)
    work.out.mkdir(parents=True, exist_ok=True)
    for f in work.out.glob("*.md"):
        f.unlink()
    entries = []
    for i, ch in enumerate(chapters):
        fname = number_to_file[ch.number][0]
        (work.out / fname).write_text(render_chapter(meta, chapters, i, created_at), encoding="utf-8")
        entries.append({"number": ch.number, "title": ch.title, "file": fname, "summary": ch.summary,
                        "keywords": ch.keywords, "tokens": estimate_tokens(ch.markdown),
                        "source_pages": f"{ch.source_pages[0]}-{ch.source_pages[1]}", "parent": ch.parent})
    Manifest(meta, created_at, entries).save(work.out / "manifest.json")

    # 6. Atomarer Export in den Vault
    progress(0.96, "Kopiere in den Zielordner …")
    target = version_dir(vault, meta)
    lock.acquire(vault)
    try:
        _replace_dir(work.out, target)
        rebuild_all(vault)
    finally:
        lock.release(vault)
    done = f"Fertig: {len(chapters)} Dateien in {target}"
    if report.ok:
        shutil.rmtree(work.dir, ignore_errors=True)  # bei Lücken bleibt der Zwischenstand für einen Neustart
    else:
        done += (f" – Achtung: {len(report.missing_summaries)} Zusammenfassung(en) und "
                 f"{len(report.missing_images)} Bildbeschreibung(en) fehlen. Erneut starten ergänzt nur diese. "
                 f"Details: {report.log_file}")
    runlog.write(done)
    progress(1.0, done)
    return target


def _replace_dir(src: Path, target: Path) -> None:
    """Version ersetzen, ohne bei einem Fehler die alte zu verlieren oder Reste zu hinterlassen."""
    tmp = target.with_name(target.name + ".tmp")
    old = target.with_name(target.name + ".old")
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.rmtree(old, ignore_errors=True)
    try:
        shutil.copytree(src, tmp)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    had_old = target.exists()
    if had_old:
        target.rename(old)
    try:
        tmp.rename(target)
    except BaseException:
        if had_old:
            old.rename(target)
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    shutil.rmtree(old, ignore_errors=True)
