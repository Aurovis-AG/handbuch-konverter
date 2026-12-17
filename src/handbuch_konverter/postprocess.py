"""Frontmatter, Navigation, Querverweise und Bildbeschreibungen."""
from __future__ import annotations

import re

import yaml

from .models import Chapter, DocMeta
from .naming import chapter_filename, index_filename

_REF = re.compile(r"((?:siehe|vgl\.|see)\s+)?(Kapitel|Abschnitt|Chapter|Section)\s+(\d+(?:\.\d+)*)",
                  re.IGNORECASE)
_LINK = re.compile(r"!?\[[^\]]*\]\([^)]*\)")
_IMG_LINE = re.compile(r"^!\[[^\]]*\]\(assets/([^)]+)\)\s*$")


def frontmatter(meta: DocMeta, ch: Chapter, created_at: str) -> str:
    data = {
        "device": meta.device, "manufacturer": meta.manufacturer, "manual_type": meta.manual_type,
        "language": meta.language, "version": meta.version, "status": meta.status,
        "chapter_number": ch.number, "chapter_title": ch.title, "parent": ch.parent,
        "source_pdf": meta.source_pdf, "source_pages": f"{ch.source_pages[0]}-{ch.source_pages[1]}",
        "summary": ch.summary, "keywords": list(ch.keywords), "created_at": created_at,
        "tags": ["manual", meta.device, meta.manual_type, meta.language.lower(), meta.version.replace(".", "-")],
    }
    if ch.sections:
        data["sections"] = list(ch.sections)
    body = yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=1000)
    return f"---\n{body}---\n"


def nav_line(meta: DocMeta, chapters: list[Chapter], i: int) -> str:
    parts = [f"⬅️ [Inhaltsverzeichnis]({index_filename(meta)})"]
    if i > 0:
        p = chapters[i - 1]
        parts.append(f"[Vorheriges: {p.number} {p.title}]({chapter_filename(meta, p.number, p.title)})")
    if i + 1 < len(chapters):
        n = chapters[i + 1]
        parts.append(f"[Nächstes: {n.number} {n.title}]({chapter_filename(meta, n.number, n.title)})")
    return " | ".join(parts) + " ➡️"


def _resolve(number: str, number_to_file: dict[str, tuple[str, str]]) -> str | None:
    n = number
    while n:
        if n in number_to_file:
            return number_to_file[n][0]
        n = n.rpartition(".")[0]
    children = sorted(k for k in number_to_file if k.startswith(number + "."))
    return number_to_file[children[0]][0] if children else None


def link_cross_refs(md: str, number_to_file: dict[str, tuple[str, str]]) -> str:
    def sub_text(text: str) -> str:
        def repl(m: re.Match) -> str:
            target = _resolve(m.group(3), number_to_file)
            return f"[{m.group(0)}]({target})" if target else m.group(0)
        return _REF.sub(repl, text)

    out, in_code = [], False
    for line in md.split("\n"):
        if line.lstrip().startswith("```"):
            in_code = not in_code
            out.append(line)
            continue
        if in_code:
            out.append(line)
            continue
        pieces, pos = [], 0
        for m in _LINK.finditer(line):
            pieces.append(sub_text(line[pos:m.start()]))
            pieces.append(m.group(0))
            pos = m.end()
        pieces.append(sub_text(line[pos:]))
        out.append("".join(pieces))
    return "\n".join(out)


def insert_image_descriptions(md: str, descriptions: dict[str, str]) -> str:
    out = []
    for line in md.split("\n"):
        out.append(line)
        m = _IMG_LINE.match(line.strip())
        if m and descriptions.get(m.group(1)):
            text = " ".join(descriptions[m.group(1)].split())
            out.append(f"\n> **Bildbeschreibung:** {text}\n")
    return "\n".join(out)


def render_chapter(meta: DocMeta, chapters: list[Chapter], i: int, created_at: str) -> str:
    ch = chapters[i]
    nav = nav_line(meta, chapters, i)
    return (f"{frontmatter(meta, ch, created_at)}\n{nav}\n\n# {ch.number} {ch.title}\n\n"
            f"{ch.markdown.strip()}\n\n---\n{nav}\n")


_SEP_LINE = re.compile(r"^\|(\s*:?-{3,}:?\s*\|)+$")
_IMG_ONLY = re.compile(r"^!\[[^\]]*\]\([^)]*\)$")


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip()[1:-1].split("|")]


def _row(cells: list[str]) -> str:
    return "| " + " | ".join(cells) + " |"


def _table(block: str) -> list[str] | None:
    lines = block.strip("\n").split("\n")
    if len(lines) >= 2 and all(l.strip().startswith("|") and l.strip().endswith("|") for l in lines) \
            and _SEP_LINE.match(lines[1].strip()):
        return [l.strip() for l in lines]
    return None


def _image_only(block: str) -> bool:
    lines = [l.strip() for l in block.strip("\n").split("\n") if l.strip()]
    return bool(lines) and all(_IMG_ONLY.match(l) for l in lines)


def _continues(first: list[str], second: list[str]) -> str | None:
    """Wie eine Folgetabelle an die erste anschliesst: 'header' (Kopf wiederholt), 'rows' oder None."""
    head1, head2 = _cells(first[0]), _cells(second[0])
    if len(head1) != len(head2):
        return None
    last = _cells(first[-1])[0] if len(first) > 2 else ""

    def follows(cell: str) -> bool:
        return last.isdigit() and cell.isdigit() and int(cell) == int(last) + 1

    if head1 == head2:
        nxt = _cells(second[2])[0] if len(second) > 2 else ""
        # gleiche Kopfzeile: nur fortsetzen, wenn eine Nummerierung weiterläuft (sonst z. B. zwei Legenden)
        return "header" if not (last.isdigit() and nxt.isdigit()) or follows(nxt) else None
    if not head2[0] and any(head2[1:]):
        return "rows"  # Zeile wurde am Seitenende abgeschnitten
    if follows(head2[0]):
        return "rows"  # Docling hat die erste Zeile der Fortsetzung als Kopf erkannt
    return None


def _join(first: list[str], second: list[str], mode: str) -> list[str]:
    rows = [_cells(l) for l in first[2:]]
    incoming = [_cells(l) for l in second[2:]]
    if mode == "rows":
        incoming.insert(0, _cells(second[0]))
    if incoming and rows and not incoming[0][0] and any(incoming[0][1:]):
        prev, cont = rows[-1], incoming.pop(0)
        for i, text in enumerate(cont):
            if text:
                prev[i] = f"{prev[i]} {text}".strip()
    return first[:2] + [_row(r) for r in rows + incoming]


def merge_split_tables(md: str) -> str:
    """Tabellen zusammenfügen, die Docling an einem Seitenumbruch geteilt hat.

    Dazwischen stehende Bilder (oft Symbole aus der Tabelle oder Kopfzeilen-Logos) kommen nach die Tabelle."""
    blocks = re.split(r"\n[ \t]*\n", md)
    out: list[str] = []
    merged = False
    i = 0
    while i < len(blocks):
        table = _table(blocks[i])
        if table is None:
            out.append(blocks[i])
            i += 1
            continue
        moved: list[str] = []
        j = i + 1
        while True:
            k = j
            while k < len(blocks) and _image_only(blocks[k]):
                k += 1
            nxt = _table(blocks[k]) if k < len(blocks) else None
            mode = _continues(table, nxt) if nxt else None
            if not mode:
                break
            table = _join(table, nxt, mode)
            moved += blocks[j:k]
            merged = True
            j = k + 1
        out.append("\n".join(table) if moved or j > i + 1 else blocks[i])
        out.extend(moved)
        i = j
    return "\n\n".join(out) if merged else md
