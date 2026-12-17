import yaml
from handbuch_konverter.models import Chapter, DocMeta
from handbuch_konverter.postprocess import (frontmatter, insert_image_descriptions, link_cross_refs, nav_line,
                                            render_chapter)
from handbuch_konverter.naming import chapter_filename, index_filename

META = DocMeta("XP200", "Siemens", "Bedienungsanleitung", "DE", "v2.1", "Aktiv", "Handbuch.pdf")
KEYS = ["device", "manufacturer", "manual_type", "language", "version", "status", "chapter_number",
        "chapter_title", "parent", "source_pdf", "source_pages", "summary", "keywords", "created_at", "tags"]


def chapters():
    return [Chapter("1", "Sicherheit", "Text", (1, 4), None, "S1", ["a"]),
            Chapter("4.2", "Filterwechsel", "Text", (5, 9), "4", "S2", ["b"]),
            Chapter("5", "Störungen: Liste", "Text", (10, 12), None, "S3", ["c"])]


def test_frontmatter_roundtrip():
    fm = frontmatter(META, chapters()[1], "2026-12-17")
    assert fm.startswith("---\n") and fm.endswith("---\n")
    data = yaml.safe_load(fm.strip().strip("-"))
    assert list(data) == KEYS
    assert data["chapter_number"] == "4.2" and data["parent"] == "4"
    assert data["source_pages"] == "5-9"
    assert data["tags"] == ["manual", "XP200", "Bedienungsanleitung", "de", "v2-1"]


def test_nav_first_and_last():
    chs = chapters()
    first = nav_line(META, chs, 0)
    assert f"[Inhaltsverzeichnis]({index_filename(META)})" in first
    assert "Vorheriges" not in first
    assert f"[Nächstes: 4.2 Filterwechsel]({chapter_filename(META, '4.2', 'Filterwechsel')})" in first
    last = nav_line(META, chs, 2)
    assert "Nächstes" not in last and "Vorheriges: 4.2" in last


def _map():
    return {c.number: (chapter_filename(META, c.number, c.title), c.title) for c in chapters()}


def test_cross_ref_known():
    out = link_cross_refs("Bitte siehe Kapitel 4.2 beachten.", _map())
    assert out == f"Bitte [siehe Kapitel 4.2]({chapter_filename(META, '4.2', 'Filterwechsel')}) beachten."


def test_cross_ref_to_parent_file_for_deeper_number():
    out = link_cross_refs("vgl. Abschnitt 4.2.3", _map())
    assert f"]({chapter_filename(META, '4.2', 'Filterwechsel')})" in out


def test_cross_ref_unknown_untouched():
    assert link_cross_refs("siehe Kapitel 9.9", _map()) == "siehe Kapitel 9.9"


def test_cross_ref_english():
    assert "](" in link_cross_refs("see Chapter 5 for details", _map())


def test_cross_ref_inside_code_and_links_untouched():
    md = "```\nsiehe Kapitel 4.2\n```\n[siehe Kapitel 1](x.md)"
    assert link_cross_refs(md, _map()) == md


def test_image_description_inserted():
    md = "A\n![Bild 1](assets/x_fig_01.png)\nB"
    out = insert_image_descriptions(md, {"x_fig_01.png": "Klemmleiste X1"})
    assert out == "A\n![Bild 1](assets/x_fig_01.png)\n\n> **Bildbeschreibung:** Klemmleiste X1\n\nB"


def test_render_chapter():
    out = render_chapter(META, chapters(), 1, "2026-12-17")
    assert out.startswith("---\n")
    assert "# 4.2 Filterwechsel" in out
    assert out.count("[Inhaltsverzeichnis]") == 2
    assert "[[" not in out


SPLIT_CONT = """Intro

| NO. | Operation | Description |
|-----|-----------|-------------|
| 1 | Log in | Manual mode |
| 3 | Click Calibrate. After this, you can continue to | Only after the previous joint |

![Bild 6](assets/x_fig_06.png)

|   | move the next joint. |   |
|---|---|---|
| 4 | Repeat Step 3 | |

Danach"""


def test_table_split_at_page_break_is_joined():
    from handbuch_konverter.postprocess import merge_split_tables
    md = merge_split_tables(SPLIT_CONT)
    lines = md.split("\n")
    rows = [l for l in lines if l.startswith("|")]
    assert len(rows) == 5  # Kopf, Trennlinie, 3 Zeilen
    assert "you can continue to move the next joint." in md
    assert rows[-1].startswith("| 4 | Repeat Step 3")
    assert md.index("| 4 |") < md.index("![Bild 6]") < md.index("Danach")


def test_repeated_header_is_dropped():
    from handbuch_konverter.postprocess import merge_split_tables
    md = ("| Position | Label |\n|---|---|\n| 1 | Logo |\n\n![Bild 7](assets/a.png)\n\n"
          "| Position | Label |\n|---|---|\n| 2 | Nameplate |\n")
    out = merge_split_tables(md)
    assert out.count("| Position | Label |") == 1 and "| 2 | Nameplate |" in out


def test_next_number_header_becomes_row():
    from handbuch_konverter.postprocess import merge_split_tables
    md = "| No. | Name |\n|---|---|\n| 1 | Robot |\n| 2 | Cable |\n\n| 3 | Pendant |\n|---|---|\n| 4 | Cabinet |\n"
    rows = [l for l in merge_split_tables(md).split("\n") if l.startswith("|")]
    assert [r.split("|")[1].strip() for r in rows] == ["No.", "---", "1", "2", "3", "4"]


def test_different_tables_stay_apart():
    from handbuch_konverter.postprocess import merge_split_tables
    md = "| No. | Name |\n|---|---|\n| 1 | Robot |\n\n| Typ | Wert |\n|---|---|\n| A | 5 |\n"
    assert merge_split_tables(md) == md
    md2 = "| A | B |\n|---|---|\n| 1 | x |\n\nText dazwischen\n\n| A | B |\n|---|---|\n| 2 | y |\n"
    assert merge_split_tables(md2) == md2
    md3 = "| A | B |\n|---|---|\n| 1 | x |\n\n| A | B | C |\n|---|---|---|\n| 2 | y | z |\n"
    assert merge_split_tables(md3) == md3


def test_two_legends_with_same_header_stay_apart():
    from handbuch_konverter.postprocess import merge_split_tables
    md = ("![A](assets/a.png)\n\n| No. | Name |\n|---|---|\n| 1 | Robot |\n| 2 | Cable |\n\n"
          "![B](assets/b.png)\n\n| No. | Name |\n|---|---|\n| 1 | Wrist |\n")
    assert merge_split_tables(md) == md
