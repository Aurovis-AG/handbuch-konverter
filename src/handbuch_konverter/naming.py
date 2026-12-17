"""Dateisichere Namen und Pfade im Vault."""
from __future__ import annotations

import re
from pathlib import Path

from .models import DocMeta

TITLE_MAX = 20   # Windows-Pfadlänge: Titel steht vollständig im Index
PART_MAX = 20    # Gerät und Manual-Typ in Ordner- und Dateinamen
VERSION_MAX = 12
PATH_LIMIT = 240  # Windows MAX_PATH (260) mit Reserve für OneDrive-Sync
_TRANSLIT = {"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"}


def safe(text: str, max_len: int | None = None) -> str:
    for k, v in _TRANSLIT.items():
        text = text.replace(k, v)
    text = re.sub(r"[^A-Za-z0-9._-]", "_", text)
    text = re.sub(r"_+", "_", text).strip("_.")
    if max_len is not None:
        text = text[:max_len].rstrip("_.")
    return text or "_"


def _parts(meta: DocMeta) -> tuple[str, str, str, str]:
    return (safe(meta.device, PART_MAX), safe(meta.manual_type, PART_MAX), safe(meta.language),
            safe(meta.version, VERSION_MAX))


def prefix(meta: DocMeta) -> str:
    return "_".join(_parts(meta))


def number_part(number: str) -> str:
    parts = number.split(".")
    head = parts[0].zfill(2) if parts[0].isdigit() else safe(parts[0])
    return "-".join([head] + [safe(p) for p in parts[1:]])


def chapter_filename(meta: DocMeta, number: str, title: str) -> str:
    return f"{prefix(meta)}_{number_part(number)}_{safe(title, TITLE_MAX)}.md"


def index_filename(meta: DocMeta) -> str:
    return f"{prefix(meta)}_00_Index.md"


def handbuecher_dir(vault: Path) -> Path:
    return Path(vault) / "Handbuecher"


def device_dir(vault: Path, device: str) -> Path:
    return handbuecher_dir(vault) / safe(device, PART_MAX)


def version_dir(vault: Path, meta: DocMeta) -> Path:
    dev, manual, lang, version = _parts(meta)
    return handbuecher_dir(vault) / dev / f"{manual}_{lang}" / version


def longest_path_len(vault: Path, meta: DocMeta) -> int:
    """Länge des längsten zu erwartenden Pfads (Kapitel mit tiefer Nummer und langem Titel)."""
    worst = f"{prefix(meta)}_00-00-00-T00_{'x' * TITLE_MAX}.md"
    return len(str(version_dir(vault, meta) / worst))
