from handbuch_konverter.models import Chapter
from handbuch_konverter.sectioning import estimate_tokens, split_by_size, split_by_headings


def chap(md, number="4", title="Wartung"):
    return Chapter(number=number, title=title, markdown=md, source_pages=(10, 30))


def filler(n_chars):
    return ("Lorem ipsum dolor sit amet. " * (n_chars // 28 + 1))[:n_chars]


def test_estimate_tokens():
    assert estimate_tokens("a" * 400) == 100


def test_small_chapter_unchanged():
    c = chap("## 4.1 A\nkurz\n## 4.2 B\nkurz")
    assert split_by_size(c, max_tokens=8000) == [c]


def test_large_chapter_split_at_subheadings():
    md = "Einleitung\n\n## 4.1 Allgemein\n" + filler(20000) + "\n\n## 4.2 Filterwechsel\n" + filler(20000)
    parts = split_by_size(chap(md), max_tokens=8000)
    assert [p.number for p in parts] == ["4.1", "4.2"]
    assert [p.title for p in parts] == ["Allgemein", "Filterwechsel"]
    assert all(p.parent == "4" for p in parts)
    assert parts[0].markdown.startswith("Einleitung")
    assert parts[1].source_pages == (10, 30)


def test_recursive_split_to_third_level():
    md = "## 4.1 A\n" + filler(400) + "\n### 4.1.1 X\n" + filler(20000) + "\n### 4.1.2 Y\n" + filler(20000) + "\n## 4.2 B\n" + filler(400)
    parts = split_by_size(chap(md), max_tokens=8000)
    assert [p.number for p in parts] == ["4.1.1", "4.1.2"]  # 4.2 ist klein und kommt zu 4.1.2
    assert parts[0].parent == "4.1"
    assert parts[1].title == "Y – B"
    assert parts[1].sections == ["Y", "B"]


def test_unnumbered_subheadings_get_sequential_numbers():
    md = "## Erster Teil\n" + filler(20000) + "\n## Zweiter Teil\n" + filler(20000)
    parts = split_by_size(chap(md), max_tokens=8000)
    assert [(p.number, p.title) for p in parts] == [("4.1", "Erster Teil"), ("4.2", "Zweiter Teil")]


def test_table_never_split():
    rows = "\n".join(f"| Zeile {i} | Wert {i} | " + "x" * 600 + " |" for i in range(80))
    md = "## 4.1 Tabelle\n| A | B | C |\n|---|---|---|\n" + rows + "\n## 4.2 Danach\n" + filler(100)
    parts = split_by_size(chap(md), max_tokens=8000)
    table_part = parts[0]
    assert all(f"| Zeile {i} |" in table_part.markdown for i in range(80))
    assert "Zeile 0" not in parts[1].markdown


def test_heading_inside_code_block_ignored():
    md = "## 4.1 A\n```\n## 4.9 kein Titel\n```\n" + filler(40000) + "\n## 4.2 B\n" + filler(40000)
    parts = split_by_size(chap(md), max_tokens=8000)
    assert [p.number for p in parts] == ["4.1", "4.2"]


def test_oversized_without_headings_split_at_paragraphs():
    md = "\n\n".join(filler(3000) for _ in range(20))  # ~15000 Tokens, keine Überschriften
    parts = split_by_size(chap(md), max_tokens=8000)
    assert [p.number for p in parts] == ["4.T1", "4.T2", "4.T3"]
    assert [p.title for p in parts] == ["Wartung (Teil 1/3)", "Wartung (Teil 2/3)", "Wartung (Teil 3/3)"]
    assert all(estimate_tokens(p.markdown) <= 8000 for p in parts)
    assert "".join(p.markdown for p in parts).replace("\n", "") == md.replace("\n", "")


def test_paragraph_split_keeps_table_whole():
    table = "\n".join(f"| Zeile {i} | " + "y" * 300 + " |" for i in range(60))
    md = filler(20000) + "\n\n" + table + "\n\n" + filler(20000)
    parts = split_by_size(chap(md), max_tokens=8000)
    holders = [p for p in parts if "| Zeile 0 |" in p.markdown]
    assert len(holders) == 1 and "| Zeile 59 |" in holders[0].markdown


def test_split_by_headings_fallback():
    md = "Titelseite\n\n# 1 Sicherheit\nText A\n## 1.1 Hinweise\nText\n## 2 Installation\nText B"
    parts = split_by_headings(md, (1, 120))
    assert [(p.number, p.title) for p in parts] == [("0", "Vorspann"), ("1", "Sicherheit"), ("2", "Installation")]
    assert "1.1 Hinweise" in parts[1].markdown


def test_split_by_headings_without_numbers():
    parts = split_by_headings("nur Text ohne Titel", (1, 5))
    assert [(p.number, p.title) for p in parts] == [("1", "Dokument")]


def test_small_sections_are_packed_together():
    md = "".join(f"## Abschnitt {i}\n" + filler(2000) + "\n" for i in range(1, 31))  # 30 x ~500 Tokens
    parts = split_by_size(chap(md, number="0", title="Vorspann"), max_tokens=8000)
    assert 2 <= len(parts) <= 3
    assert all(estimate_tokens(p.markdown) <= 8000 for p in parts)
    assert parts[0].number == "0.1" and parts[0].title == f"Abschnitt 1 – {parts[0].sections[-1]}"
    assert "## Abschnitt 2\n" in parts[0].markdown
    assert sum(len(p.sections) for p in parts) == 30
    assert len({p.number for p in parts}) == len(parts)


def test_single_section_group_keeps_old_shape():
    md = "## 4.1 A\n" + filler(30000) + "\n## 4.2 B\n" + filler(30000)
    parts = split_by_size(chap(md), max_tokens=8000)
    assert [(p.number, p.title, p.sections) for p in parts] == [("4.1", "A", []), ("4.2", "B", [])]
