import pymupdf
import pytest


def _png_bytes():
    pix = pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 40), 0)
    pix.clear_with(180)
    return pix.tobytes("png")


@pytest.fixture
def make_pdf(tmp_path):
    def _make(pages: int, toc=None, tables: bool = False, image: bool = False, name: str = "test.pdf", texts=None):
        doc = pymupdf.open()
        for i in range(pages):
            page = doc.new_page()
            text = texts[i] if texts else f"Seite {i + 1} Inhalt"
            page.insert_text((72, 72), text, fontsize=11)
            if tables and i == 0:
                y = 120
                for r in range(3):
                    for c in range(3):
                        page.draw_rect(pymupdf.Rect(72 + c * 100, y + r * 20, 172 + c * 100, y + (r + 1) * 20))
                        page.insert_text((76 + c * 100, y + r * 20 + 14), f"Z{r}S{c}", fontsize=9)
            if image and i == 0:
                page.insert_image(pymupdf.Rect(72, 250, 272, 383), stream=_png_bytes())
        if toc:
            doc.set_toc(toc)
        path = tmp_path / name
        doc.save(path)
        return path
    return _make
