"""PDF→Markdown mit Docling; Bilder als Dateien in assets/."""
from __future__ import annotations

import re
import shutil
import tempfile
from pathlib import Path
from typing import Protocol

_IMG = re.compile(r"!\[[^\]]*\]\(([^)\s]+\.png)\)")


class PdfConverter(Protocol):
    def convert(self, pdf: Path, assets_dir: Path, image_prefix: str) -> tuple[str, list[Path]]: ...


def relocate_images(md: str, artifacts_dir: Path, assets_dir: Path, image_prefix: str) -> tuple[str, list[Path]]:
    """Verschiebt von Docling erzeugte Bilder nach assets_dir und schreibt die Links um."""
    artifacts_dir = Path(artifacts_dir)
    images: list[Path] = []

    def repl(m: re.Match) -> str:
        src = Path(m.group(1))
        candidate = src if src.is_absolute() else artifacts_dir / src.name
        if not candidate.exists():
            candidate = artifacts_dir / src.name
        if not candidate.exists():
            return m.group(0)
        assets_dir.mkdir(parents=True, exist_ok=True)
        name = f"{image_prefix}_fig_{len(images) + 1:02d}.png"
        target = assets_dir / name
        shutil.move(str(candidate), target)
        images.append(target)
        return f"![Bild {len(images)}](assets/{name})"

    return _IMG.sub(repl, md), images


_HEADINGS = {"section_header", "title", "page_header"}
_FLOW = {"text", "paragraph", "list_item", "table", "code", "formula"}


def _boxes(doc, item) -> tuple[int, float, float, float, float, set[str]] | None:
    """Seite und Umriss (von oben gemessen) eines Elements samt Unterelementen, dazu ihre Arten."""
    page, l, t, r, b, labels = None, 1e9, 1e9, -1e9, -1e9, set()
    stack = [item]
    while stack:
        node = stack.pop()
        label = getattr(getattr(node, "label", None), "value", None)
        for prov in getattr(node, "prov", None) or []:
            if page is None:
                page = prov.page_no
            if prov.page_no != page:
                continue
            size = doc.pages[page].size if page in doc.pages else None
            box = prov.bbox.to_top_left_origin(size.height) if size else prov.bbox
            l, t, r, b = min(l, box.l), min(t, box.t), max(r, box.r), max(b, box.b)
            if label:
                labels.add(label)
        stack.extend(child.resolve(doc) for child in getattr(node, "children", None) or [])
    return None if page is None else (page, l, t, r, b, labels)


def _columns(entries) -> bool:
    """Echte Spalten: zwei Fliesstext-Blöcke nebeneinander auf gleicher Höhe."""
    flow = [e for e in entries if e[5] & _FLOW and not e[5] & _HEADINGS]
    for i, a in enumerate(flow):
        for c in flow[i + 1:]:
            overlap_y = min(a[4], c[4]) - max(a[2], c[2])
            side_by_side = a[3] <= c[1] or c[3] <= a[1]
            if side_by_side and overlap_y > 0.5 * min(a[4] - a[2], c[4] - c[2]):
                return True
    return False


def reorder_by_position(doc) -> int:
    """Lesereihenfolge pro Seite von oben nach unten korrigieren.

    Docling stellt bei Handbüchern mit Überschriften am linken Rand und eingerücktem Text oft alle
    Überschriften einer Seite vor den ganzen Text. Seiten mit echten Textspalten bleiben unverändert.
    Gibt die Zahl der umsortierten Seiten zurück."""
    runs: list[list[tuple]] = []  # aufeinanderfolgende Elemente derselben Seite
    page = None
    for ref in doc.body.children:
        box = _boxes(doc, ref.resolve(doc))
        if runs and (box is None or box[0] == page):
            runs[-1].append((ref, box))
        else:
            runs.append([(ref, box)])
            page = box[0] if box else None
    changed, result = 0, []
    for run in runs:
        boxes = [b for _, b in run if b is not None]
        if len(boxes) < 2 or _columns(boxes):
            result.extend(ref for ref, _ in run)
            continue
        keyed, last = [], (0.0, 0.0)
        for ref, box in run:
            if box is not None:
                head = bool(box[5] & _HEADINGS)
                last = (box[2] - (6 if head else 0), box[1])
            keyed.append((last, ref))  # Elemente ohne Position bleiben bei ihrem Vorgänger
        ordered = [ref for _, ref in sorted(keyed, key=lambda k: k[0])]
        if [r.cref for r in ordered] != [r.cref for r, _ in run]:
            changed += 1
        result.extend(ordered)
    doc.body.children = result
    return changed


class DoclingPdfConverter:
    def __init__(self, ocr: bool = True):
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import (AcceleratorDevice, AcceleratorOptions,
                                                        PdfPipelineOptions)
        from docling.document_converter import DocumentConverter, PdfFormatOption

        opts = PdfPipelineOptions()
        opts.do_table_structure = True
        opts.do_ocr = ocr
        opts.generate_picture_images = True
        opts.images_scale = 2.0
        opts.accelerator_options = AcceleratorOptions(device=AcceleratorDevice.AUTO)
        self._converter = DocumentConverter(
            format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})

    def convert(self, pdf: Path, assets_dir: Path, image_prefix: str) -> tuple[str, list[Path]]:
        from docling_core.types.doc import ImageRefMode

        doc = self._converter.convert(str(pdf)).document
        reorder_by_position(doc)
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            md_file = tmp_path / "out.md"
            artifacts = tmp_path / "artifacts"
            doc.save_as_markdown(md_file, artifacts_dir=artifacts, image_mode=ImageRefMode.REFERENCED,
                                 escaping_underscores=False)
            md = md_file.read_text(encoding="utf-8")
            return relocate_images(md, artifacts, Path(assets_dir), image_prefix)
