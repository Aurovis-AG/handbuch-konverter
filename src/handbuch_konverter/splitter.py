"""PDF anhand der Lesezeichen (Ebene 1) in Kapitel-PDFs teilen."""
from __future__ import annotations

import re
from pathlib import Path

import pymupdf

from .models import ChapterSpec

_NUM = re.compile(r"^\s*(\d+)(?:[.)]?\s+|(?=[A-ZÄÖÜ][a-zäöüß]))(.*)$")  # "3 Titel" oder "3Titel"


def read_chapters(pdf: Path, block_size: int = 50) -> tuple[list[ChapterSpec], bool]:
    with pymupdf.open(pdf) as doc:
        n = doc.page_count
        top = [(title.strip(), page) for level, title, page, *_ in doc.get_toc(simple=True)
               if level == 1 and page >= 1]
    top.sort(key=lambda t: t[1])
    if not top:
        return [ChapterSpec(f"B{i // block_size + 1}", f"Seiten {i + 1}-{min(i + block_size, n)}",
                            i + 1, min(i + block_size, n)) for i in range(0, n, block_size)], False

    specs: list[ChapterSpec] = []
    if top[0][1] > 1:
        specs.append(ChapterSpec("0", "Vorspann", 1, top[0][1] - 1))
    parsed = [(_NUM.match(t), t) for t, _ in top]
    any_numbered = any(m for m, _ in parsed)
    used: set[str] = set()
    seen_numbered = False
    extra = {"V": 0, "A": 0}
    for idx, ((m, title), (_, start)) in enumerate(zip(parsed, top)):
        end = top[idx + 1][1] - 1 if idx + 1 < len(top) else n
        if end < start:  # mehrere Lesezeichen auf derselben Seite
            end = start
        if m:
            number, clean = m.group(1), m.group(2).strip()
            seen_numbered = True
        elif any_numbered:  # Vorspann (V1, V2 …) bzw. Anhang (A1, A2 …) ohne Nummer
            kind = "A" if seen_numbered else "V"
            extra[kind] += 1
            number, clean = f"{kind}{extra[kind]}", title
        else:
            number, clean = str(idx + 1), title
        while number in used:
            number += "b"
        used.add(number)
        specs.append(ChapterSpec(number, clean or title, start, end))
    return specs, True


def split_pdf(pdf: Path, specs: list[ChapterSpec], out_dir: Path) -> list[Path]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []
    with pymupdf.open(pdf) as src:
        for i, s in enumerate(specs):
            part = pymupdf.open()
            part.insert_pdf(src, from_page=s.start_page - 1, to_page=s.end_page - 1)
            path = out_dir / f"teil_{i:03d}.pdf"
            part.save(path)
            part.close()
            files.append(path)
    return files
