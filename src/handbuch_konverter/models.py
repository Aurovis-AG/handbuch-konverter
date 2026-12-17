"""Datenmodelle des Handbuch-Konverters."""
from __future__ import annotations

from dataclasses import dataclass, field

STATUSES = ("Aktiv", "Archiviert", "Entwurf")
LANGUAGES = ("DE", "EN")


@dataclass
class DocMeta:
    device: str
    manufacturer: str
    manual_type: str
    language: str
    version: str
    status: str
    source_pdf: str

    @property
    def key(self) -> tuple[str, str, str, str]:
        return (self.device, self.manual_type, self.language, self.version)


@dataclass
class ChapterSpec:
    number: str
    title: str
    start_page: int  # 1-basiert, inklusive
    end_page: int


@dataclass
class Chapter:
    number: str
    title: str
    markdown: str
    source_pages: tuple[int, int]
    parent: str | None = None
    summary: str = ""
    keywords: list[str] = field(default_factory=list)
    sections: list[str] = field(default_factory=list)  # bei zusammengefassten Abschnitten deren Titel
