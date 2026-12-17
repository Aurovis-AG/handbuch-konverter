"""Pflichtfelder des Konvertier-Formulars."""
from __future__ import annotations

REQUIRED = {"device": "Gerät / Modell", "manufacturer": "Hersteller", "manual_type": "Manual-Typ",
            "language": "Sprache", "version": "Version", "status": "Status"}


def missing_fields(form: dict) -> list[str]:
    return [label for key, label in REQUIRED.items() if not str(form.get(key) or "").strip()]


def path_problem(vault, meta) -> str | None:
    """Meldung, wenn die Pfade im Zielordner für Windows zu lang würden."""
    from .naming import PATH_LIMIT, longest_path_len
    length = longest_path_len(vault, meta)
    if length > PATH_LIMIT:
        return (f"Die Dateipfade würden zu lang für Windows ({length} von max. {PATH_LIMIT} Zeichen). "
                "Bitte einen kürzeren Zielordner oder kürzere Angaben (Gerät, Manual-Typ, Version) wählen.")
    return None
