"""Markdown-Kapitel nach Grösse und Überschriften aufteilen."""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from .models import Chapter

log = logging.getLogger(__name__)

_HEADING = re.compile(r"^(#{1,6})\s+(?:(\d+(?:\.\d+)*)\.?\s+)?(.+?)\s*#*\s*$")


def estimate_tokens(text: str) -> int:
    return len(text) // 4


@dataclass
class _Heading:
    line: int
    level: int
    number: str | None
    title: str


def _headings(lines: list[str]) -> list[_Heading]:
    found: list[_Heading] = []
    in_code = False
    for i, line in enumerate(lines):
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = _HEADING.match(line)
        if m:
            found.append(_Heading(i, len(m.group(1)), m.group(2), m.group(3).strip()))
    return found


def _children(headings: list[_Heading], parent: str) -> list[_Heading]:
    depth = parent.count(".") + 1
    numbered = [h for h in headings if h.number and h.number.startswith(parent + ".")
                and h.number.count(".") == depth]
    if numbered:
        return numbered
    others = [h for h in headings if h.number != parent]
    if not others:
        return []
    level = min(h.level for h in others)
    return [h for h in others if h.level == level]


def split_by_size(chapter: Chapter, max_tokens: int = 8000) -> list[Chapter]:
    """Zu grosse Kapitel an Überschriften teilen und kleine Abschnitte wieder zu Dateien bündeln."""
    if estimate_tokens(chapter.markdown) <= max_tokens:
        return [chapter]
    return _pack(_atoms(chapter, max_tokens), max_tokens)


def _atoms(chapter: Chapter, max_tokens: int) -> list[Chapter]:
    """Kleinste nötige Teile: jeder passt in eine Datei."""
    if estimate_tokens(chapter.markdown) <= max_tokens:
        return [chapter]
    lines = chapter.markdown.split("\n")
    children = _children(_headings(lines), chapter.number)
    if not children:
        return _split_paragraphs(chapter, max_tokens)
    intro = "\n".join(lines[: children[0].line]).strip()
    result: list[Chapter] = []
    for idx, h in enumerate(children):
        end = children[idx + 1].line if idx + 1 < len(children) else len(lines)
        body = "\n".join(lines[h.line + 1: end]).strip()
        if idx == 0 and intro:
            body = intro + "\n\n" + body
        number = h.number if h.number and h.number.startswith(chapter.number + ".") else f"{chapter.number}.{idx + 1}"
        part = Chapter(number=number, title=h.title, markdown=body,
                       source_pages=chapter.source_pages, parent=chapter.number)
        result.extend(_atoms(part, max_tokens))
    return result


def _pack(atoms: list[Chapter], max_tokens: int) -> list[Chapter]:
    """Aufeinanderfolgende kleine Teile zu Dateien bis ca. max_tokens zusammenfassen."""
    limit = int(max_tokens * 4 * 0.9)  # Platz für Frontmatter und Navigation
    groups: list[list[Chapter]] = []
    size = 0
    for a in atoms:
        cost = len(a.markdown) + len(a.title) + 6
        if groups and size + cost <= limit:
            groups[-1].append(a)
            size += cost
        else:
            groups.append([a])
            size = cost
    result: list[Chapter] = []
    for g in groups:
        if len(g) == 1:
            result.append(g[0])
            continue
        md = "\n\n".join(f"## {a.title}\n\n{a.markdown}".rstrip() for a in g)
        result.append(Chapter(number=g[0].number, title=f"{g[0].title} – {g[-1].title}", markdown=md,
                              source_pages=g[0].source_pages, parent=g[0].parent,
                              sections=[a.title for a in g]))
    return result


def _blocks(markdown: str) -> list[str]:
    """Absätze an Leerzeilen trennen; Codeblöcke bleiben ganz (Tabellen enthalten keine Leerzeilen)."""
    blocks, current, in_code = [], [], False
    for line in markdown.split("\n"):
        if line.lstrip().startswith("```"):
            in_code = not in_code
        if not line.strip() and not in_code:
            if current:
                blocks.append("\n".join(current))
                current = []
            continue
        current.append(line)
    if current:
        blocks.append("\n".join(current))
    return blocks


def _split_paragraphs(chapter: Chapter, max_tokens: int) -> list[Chapter]:
    limit = int(max_tokens * 4 * 0.9)  # Platz für Frontmatter und Navigation
    groups: list[list[str]] = [[]]
    size = 0
    for block in _blocks(chapter.markdown):
        if groups[-1] and size + len(block) + 2 > limit:
            groups.append([])
            size = 0
        groups[-1].append(block)
        size += len(block) + 2
    if len(groups) == 1:
        log.warning("Kapitel %s ist zu gross (%d Tokens) und lässt sich nicht teilen.",
                    chapter.number, estimate_tokens(chapter.markdown))
        return [chapter]
    n = len(groups)
    return [Chapter(number=f"{chapter.number}.T{k}", title=f"{chapter.title} (Teil {k}/{n})",
                    markdown="\n\n".join(g), source_pages=chapter.source_pages, parent=chapter.number)
            for k, g in enumerate(groups, 1)]


def split_by_headings(markdown: str, source_pages: tuple[int, int]) -> list[Chapter]:
    lines = markdown.split("\n")
    tops = [h for h in _headings(lines) if h.level <= 2 and h.number and "." not in h.number]
    if not tops:
        return [Chapter("1", "Dokument", markdown.strip(), source_pages)]
    result: list[Chapter] = []
    front = "\n".join(lines[: tops[0].line]).strip()
    if front:
        result.append(Chapter("0", "Vorspann", front, source_pages))
    for idx, h in enumerate(tops):
        end = tops[idx + 1].line if idx + 1 < len(tops) else len(lines)
        result.append(Chapter(h.number, h.title, "\n".join(lines[h.line + 1: end]).strip(), source_pages))
    return result
