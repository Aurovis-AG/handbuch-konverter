import pymupdf
from handbuch_konverter.splitter import read_chapters, split_pdf

TOC = [[1, "1 Sicherheit", 1], [2, "1.1 Hinweise", 2], [1, "2 Installation", 5], [1, "3 Wartung", 20]]


def test_outline_chapters(make_pdf):
    specs, has_outline = read_chapters(make_pdf(30, toc=TOC))
    assert has_outline
    assert [(s.number, s.title, s.start_page, s.end_page) for s in specs] == [
        ("1", "Sicherheit", 1, 4), ("2", "Installation", 5, 19), ("3", "Wartung", 20, 30)]


def test_front_matter_becomes_vorspann(make_pdf):
    specs, _ = read_chapters(make_pdf(10, toc=[[1, "1 Einleitung", 3]]))
    assert (specs[0].number, specs[0].title, specs[0].start_page, specs[0].end_page) == ("0", "Vorspann", 1, 2)


def test_unnumbered_bookmarks_numbered_sequentially(make_pdf):
    specs, _ = read_chapters(make_pdf(6, toc=[[1, "Safety", 1], [1, "Setup", 4]]))
    assert [(s.number, s.title) for s in specs] == [("1", "Safety"), ("2", "Setup")]


def test_no_outline_blocks(make_pdf):
    specs, has_outline = read_chapters(make_pdf(120))
    assert not has_outline
    assert [(s.number, s.start_page, s.end_page) for s in specs] == [("B1", 1, 50), ("B2", 51, 100), ("B3", 101, 120)]


def test_split_page_counts(make_pdf, tmp_path):
    pdf = make_pdf(30, toc=TOC)
    specs, _ = read_chapters(pdf)
    files = split_pdf(pdf, specs, tmp_path / "out")
    assert [pymupdf.open(f).page_count for f in files] == [4, 15, 11]


def test_unnumbered_bookmarks_do_not_steal_real_numbers(make_pdf):
    toc = [[1, "Inhaltsverzeichnis", 1], [1, "Vorwort", 2], [1, "1 Sicherheit", 3], [1, "2 Aufbau", 4],
           [1, "3 Wartung", 5], [1, "Anhang A", 6]]
    specs, _ = read_chapters(make_pdf(7, toc=toc))
    numbers = [s.number for s in specs]
    assert [n for s, n in zip(specs, numbers) if s.title in ("Sicherheit", "Aufbau", "Wartung")] == ["1", "2", "3"]
    assert len(set(numbers)) == len(numbers)
    assert not any(n.isdigit() for s, n in zip(specs, numbers) if s.title in ("Inhaltsverzeichnis", "Vorwort", "Anhang A"))


def test_bookmark_number_without_space(make_pdf):
    specs, _ = read_chapters(make_pdf(9, toc=[[1, "1Safety", 1], [1, "2 Setup", 4], [1, "3Product Overview", 7]]))
    assert [(s.number, s.title) for s in specs] == [("1", "Safety"), ("2", "Setup"), ("3", "Product Overview")]


def test_digit_letter_word_is_not_a_number(make_pdf):
    specs, _ = read_chapters(make_pdf(4, toc=[[1, "3D printing", 1], [1, "Setup", 3]]))
    assert [s.title for s in specs] == ["3D printing", "Setup"]
