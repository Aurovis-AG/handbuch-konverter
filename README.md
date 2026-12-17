# Handbuch-Konverter – Wissensdatenbank aus Geräte-Handbüchern

Wandelt grosse PDF-Handbücher (bis ~1'000 Seiten) in eine Wissensdatenbank aus Markdown-Dateien um,
die KI-Agenten wie Claude oder ChatGPT gezielt durchsuchen können.

**Die Idee:** Ein Agent soll für eine Frage nicht ein ganzes 1000-Seiten-Manual laden (das verbraucht
alle Tokens), sondern zuerst eine kompakte Übersicht lesen und dann nur die passenden Kapitel öffnen.
Beispiel: Die Frage „Wie mache ich eine Nullpunktkalibrierung beim NB4?“ braucht so rund 7'000 Tokens
statt des ganzen Handbuchs. Der Ordner lässt sich zusätzlich in Obsidian öffnen und pflegen.

**Was das Tool macht**

- Teilt das PDF anhand der Lesezeichen in Kapitel und wandelt sie mit [Docling](https://github.com/docling-project/docling)
  in Markdown um (Tabellen, Bilder, Überschriften; korrigiert die Lesereihenfolge bei Randüberschriften
  und fügt am Seitenumbruch getrennte Tabellen wieder zusammen).
- Bündelt kleine Abschnitte zu Dateien von bis zu ca. 8000 Tokens und teilt zu grosse Kapitel.
- Lässt pro Datei eine kurze Zusammenfassung mit Stichworten und Bildbeschreibungen erstellen
  (Claude oder ChatGPT, wählbar; Icons werden übersprungen).
- Erzeugt Übersichten pro Gerät und Version, Navigation, Querverweise und eine `CLAUDE.md`/`AGENTS.md`
  mit Anleitung für Agenten.
- Verwaltet mehrere Geräte, Handbuch-Typen, Sprachen und Versionen (Status Aktiv/Archiviert/Entwurf)
  mit einer Bestandsübersicht in der Oberfläche.

## Installation (Windows)

1. **Python 3.12** installieren: <https://www.python.org/downloads/> (Häkchen „Add python.exe to PATH“).
2. Dieses Repository herunterladen (*Code → Download ZIP* oder `git clone`) und an einen festen Ort legen,
   z. B. `C:\Programme\handbuch-konverter`.
3. **`start.bat` doppelklicken.** Beim ersten Start wird alles installiert (Docling inkl. KI-Modelle,
   das dauert einige Minuten und braucht ca. 3–6 GB). Danach öffnet sich das Tool im Browser.

**Grafikkarte:** Hat der PC eine NVIDIA-Karte, lädt `start.bat` einmalig PyTorch mit
GPU-Unterstützung nach (ca. 3 GB). Docling erkennt Layout und Tabellen dann auf der GPU, was deutlich
schneller ist. In der Seitenleiste steht, ob das Tool auf GPU oder CPU rechnet. Schlägt die Einrichtung
fehl, läuft alles weiter auf der CPU; für einen neuen Versuch `.venv\cuda.ok` löschen und `start.bat` starten.

Beim ersten Konvertieren lädt Docling seine Erkennungsmodelle aus dem Internet (Hugging Face) herunter.

## Einrichtung im Tool

- **Einstellungen:** KI-Anbieter wählen (Claude oder ChatGPT), Modell prüfen und den API-Schlüssel
  eintragen. Der Schlüssel wird im Windows-Anmeldeinformationsspeicher gespeichert, nicht in einer Datei.
  - Claude: <https://console.anthropic.com> → *API Keys*
  - ChatGPT: <https://platform.openai.com> → *API keys*
  - Mit „Verbindung testen“ prüfen.
- **Zielordner** (links): mit „📁 Ordner wählen …“ den lokal synchronisierten SharePoint-Ordner der Wissensdatenbank auswählen (anfangs leer) oder den Pfad eintippen.

## Bedienung

- **Bestand:** alle vorhandenen Handbücher mit Gerät, Manual, Sprache, Version, Status. Hier kann der
  Status geändert werden (beim Aktivieren einer neuen Version wird angeboten, die alte zu archivieren).
- **Konvertieren:** PDF(s) hineinziehen, Pflichtfelder ausfüllen, „Konvertieren“. Ein abgebrochener Lauf
  setzt beim nächsten Start mit denselben Angaben dort fort, wo er aufgehört hat.
  - *Bilder beschreiben:* Icons und kleine Symbole (unter ca. 200 Pixel) werden übersprungen.
  - *Gescanntes PDF (OCR):* nur ankreuzen, wenn sich der Text im PDF nicht markieren lässt (deutlich langsamer).
- **Kosten und Tempo:** Standardmodelle sind Claude Haiku 5.5 bzw. gpt-6-luna (günstig, reicht für
  Zusammenfassungen und Bildbeschreibungen). Kleine Abschnitte werden zu Dateien von bis zu ca. 8000 Tokens
  gebündelt, die KI-Aufrufe laufen parallel.

## Ergebnis im Zielordner

```text
CLAUDE.md / AGENTS.md          Anleitung für KI-Agenten (wird automatisch erzeugt)
Handbuecher/
├── INDEX.md                   alle Geräte und aktiven Versionen
└── XP200/
    ├── XP200_Uebersicht.md    alle Manuals und Versionen
    └── Bedienungsanleitung_DE/
        └── v2.1/
            ├── XP200_Bedienungsanleitung_DE_v2.1_00_Index.md   Kapitel mit Zusammenfassung und Stichworten
            ├── XP200_Bedienungsanleitung_DE_v2.1_04-2_Filterwechsel.md
            ├── manifest.json
            └── assets/                                        Bilder
```

Die Dateien nicht von Hand bearbeiten: Übersichten werden bei jedem Lauf neu erzeugt.

## Wichtig für SharePoint / OneDrive

- Den Zielordner im Explorer mit Rechtsklick auf **„Immer auf diesem Gerät behalten“** stellen.
  Sonst kann ein KI-Agent die Dateien nicht zuverlässig öffnen und durchsuchen.
- Konvertieren immer nur eine Person gleichzeitig (das Tool sperrt den Ordner während des Schreibens
  und zeigt an, wer gerade schreibt).

## Obsidian

- Ordner als Vault öffnen. Einstellungen → *Dateien und Links*: **„Wikilinks verwenden“ ausschalten**,
  Linkformat „Relativer Pfad zur Datei“.
- Damit sich Benutzer nicht gegenseitig die Ansicht überschreiben: Einstellungen → *Dateien und Links* →
  *Konfigurationsordner überschreiben* (z. B. `.obsidian-<name>`) oder den Ordner `.obsidian` vom
  Sync ausschliessen.

## KI-Agent anbinden

- **Claude Desktop / Cowork:** den Zielordner als Ordner freigeben und z. B. fragen:
  „Wie wechsle ich beim XP200 den Filter?“ Die Datei `CLAUDE.md` sagt dem Agenten, wie er suchen soll.
- **Claude Code:** im Zielordner starten; `CLAUDE.md` wird automatisch gelesen.
- **ChatGPT / Codex:** Codex im Zielordner öffnen; `AGENTS.md` wird automatisch gelesen.
- **Für mehrere Personen:** Jeder synchronisiert den SharePoint-Ordner per OneDrive lokal und arbeitet
  gleich. Neue Handbücher erscheinen automatisch bei allen.

## Qualität prüfen

```bat
.venv\Scripts\python.exe -m handbuch_konverter.check "<Zielordner>\Handbuecher\XP200\Bedienungsanleitung_DE\v2.1"
```

Zeigt Anzahl Dateien, grösste Datei, zu grosse Dateien, Tabellen, Bilder ohne Beschreibung,
kaputte Links und fehlende Zusammenfassungen.

**Test nach dem ersten Handbuch:** 10 typische Fragen an Claude mit Zugriff auf den Ordner stellen und
prüfen, ob die Antwort stimmt, die aktive Version verwendet wurde und nur wenige Dateien geöffnet wurden.

## Entwicklung

```bat
.venv\Scripts\python.exe -m pip install -e .[dev]
.venv\Scripts\python.exe -m pytest              REM schnelle Tests
.venv\Scripts\python.exe -m pytest -m slow      REM Docling-Volltest (lädt Modelle)
set HK_LIVE=1 & .venv\Scripts\python.exe -m pytest -m live   REM echter API-Aufruf
```
