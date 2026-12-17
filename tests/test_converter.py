import pytest
from handbuch_konverter.converter import relocate_images


def test_relocate_images_renames_and_rewrites(tmp_path):
    art = tmp_path / "art"
    art.mkdir()
    (art / "image_000000_abc.png").write_bytes(b"png1")
    (art / "image_000001_def.png").write_bytes(b"png2")
    md = f"Text\n\n![Image]({art}/image_000000_abc.png)\n\nMehr\n\n![Image](art/image_000001_def.png)\n"
    assets = tmp_path / "assets"
    new_md, images = relocate_images(md, art, assets, "XP200_v2.1_k03")
    assert "![Bild 1](assets/XP200_v2.1_k03_fig_01.png)" in new_md
    assert "![Bild 2](assets/XP200_v2.1_k03_fig_02.png)" in new_md
    assert [p.name for p in images] == ["XP200_v2.1_k03_fig_01.png", "XP200_v2.1_k03_fig_02.png"]
    assert (assets / "XP200_v2.1_k03_fig_02.png").read_bytes() == b"png2"


def test_relocate_images_leaves_foreign_links(tmp_path):
    md = "![x](https://example.com/a.png)"
    new_md, images = relocate_images(md, tmp_path, tmp_path / "assets", "p")
    assert new_md == md and images == []


@pytest.mark.slow
def test_docling_table_and_image(make_pdf, tmp_path):
    from handbuch_konverter.converter import DoclingPdfConverter
    pdf = make_pdf(1, tables=True, image=True, texts=["1 Sicherheit"])
    md, images = DoclingPdfConverter().convert(pdf, tmp_path / "assets", "X")
    assert "Z1S1" in md and "|" in md
    assert "data:image" not in md
    assert len(images) == 1 and images[0].exists()
    assert "](assets/X_fig_01.png)" in md


def _doc(items, height=800):
    """items: (art, text, left, top, right, bottom) in Docling-Reihenfolge, Koordinaten von oben."""
    from docling_core.types.doc import (BoundingBox, CoordOrigin, DocItemLabel, DoclingDocument,
                                        ProvenanceItem, Size)
    doc = DoclingDocument(name="t")
    doc.add_page(page_no=1, size=Size(width=600, height=height))
    for art, text, l, t, r, b in items:
        # Docling liefert PDF-Koordinaten mit Ursprung unten links
        prov = ProvenanceItem(page_no=1, charspan=(0, len(text)), bbox=BoundingBox(
            l=l, t=height - t, r=r, b=height - b, coord_origin=CoordOrigin.BOTTOMLEFT))
        if art == "h":
            doc.add_heading(text, level=2, prov=prov)
        else:
            doc.add_text(DocItemLabel.TEXT, text, prov=prov)
    return doc


def _texts(doc):
    return [ref.resolve(doc).text for ref in doc.body.children]


def test_margin_headings_get_back_to_their_text():
    from handbuch_konverter.converter import reorder_by_position
    # Docling hat alle Überschriften (linke Spalte) vor den eingerückten Fliesstext gestellt
    doc = _doc([("h", "3.1 Introduction", 20, 100, 200, 115), ("h", "3.1.1 Overview", 20, 125, 200, 140),
                ("h", "3.1.2 IP67", 20, 200, 200, 215), ("t", "NB4 compact", 160, 150, 580, 190),
                ("t", "IP67 seals", 160, 225, 580, 260)])
    assert reorder_by_position(doc) == 1
    assert _texts(doc) == ["3.1 Introduction", "3.1.1 Overview", "NB4 compact", "3.1.2 IP67", "IP67 seals"]
    md = doc.export_to_markdown()
    assert md.index("3.1.1 Overview") < md.index("NB4 compact") < md.index("3.1.2 IP67") < md.index("IP67 seals")


def test_pages_are_not_mixed():
    from docling_core.types.doc import BoundingBox, CoordOrigin, DocItemLabel, DoclingDocument, ProvenanceItem, Size
    from handbuch_konverter.converter import reorder_by_position
    doc = DoclingDocument(name="t")
    for n in (1, 2):
        doc.add_page(page_no=n, size=Size(width=600, height=800))
    for text, page, top in [("S1 unten", 1, 500), ("S1 oben", 1, 100), ("S2 oben", 2, 100)]:
        doc.add_text(DocItemLabel.TEXT, text, prov=ProvenanceItem(page_no=page, charspan=(0, 1), bbox=BoundingBox(
            l=50, t=800 - top, r=550, b=800 - top - 50, coord_origin=CoordOrigin.BOTTOMLEFT)))
    reorder_by_position(doc)
    assert _texts(doc) == ["S1 oben", "S1 unten", "S2 oben"]


def test_heading_beside_text_counts_as_margin_heading():
    from handbuch_konverter.converter import reorder_by_position
    doc = _doc([("h", "A", 20, 100, 140, 115), ("h", "B", 20, 200, 140, 215),
                ("t", "zu A", 160, 100, 580, 180), ("t", "zu B", 160, 200, 580, 280)])
    reorder_by_position(doc)
    assert _texts(doc) == ["A", "zu A", "B", "zu B"]


def test_real_two_columns_keep_docling_order():
    from handbuch_konverter.converter import reorder_by_position
    doc = _doc([("t", "links 1", 20, 100, 290, 300), ("t", "links 2", 20, 310, 290, 500),
                ("t", "rechts 1", 310, 100, 580, 300), ("t", "rechts 2", 310, 310, 580, 500)])
    assert reorder_by_position(doc) == 0
    assert _texts(doc) == ["links 1", "links 2", "rechts 1", "rechts 2"]
