> **Hinweis:** Planungsdokument vom 17.12.2026. Einzelne Angaben (z. B. Standardmodelle) wurden später geändert; massgebend ist das README.

# Design: Handbuch-Wissensdatenbank für KI-Agenten

Stand: 2026-12-17 · Grundlage: [pdf-zu-obsidian-anleitung.md](../pdf-zu-obsidian-anleitung.md)

## 1. Absicht und Warum

Im Unternehmen sollen umfangreiche, öffentliche Geräte-Handbücher (PDF, bis ca. 1'000 Seiten, mit Tabellen und Bildern) als Wissensquelle für KI-Agenten (primär Claude) dienen.

**Problem heute:** Gibt man einem Agenten ein ganzes 1'000-Seiten-Handbuch, verbraucht er sein Kontextfenster bzw. seine Tokens, bevor er antworten kann, obwohl er meist nur wenige Seiten braucht.

**Ziel:** Ein Konverter zerlegt jedes Handbuch in kleine, gut beschriebene Markdown-Dateien in einem Ordner. Ein Agent findet **selbst** die passenden Dateien und liest **nur diese**. Menschen können denselben Ordner in Obsidian ansehen und prüfen.

**Erfolg heisst:** Auf eine Frage wie „Wie wechsle ich beim XP200 den Filter?“ öffnet der Agent eine kurze Übersicht und danach ein bis zwei Kapitel-Dateien, statt das ganze Handbuch zu laden, und antwortet aus der aktiven Version.

## 2. Ziele, Nicht-Ziele, Anti-Ziele

**Ziele**
- PDF + Metadaten rein, Kapitel-Markdown + Übersichten + Bilder raus, abgelegt im lokal synchronisierten SharePoint-Ordner.
- Eine „Landkarte“ (Übersichtsdateien mit Zusammenfassungen und Stichworten), über die ein Agent in wenigen Schritten zur richtigen Datei findet.
- Versionen pro Gerät sauber getrennt, nur „Aktiv“ ist Standard für Antworten.
- Bilder werden als Dateien abgelegt und per Claude-API in Text beschrieben, damit ein Text-Agent sie „lesen“ kann.

**Nicht-Ziele (vorerst)**
- Keine eigene Vektordatenbank / RAG. Erst wenn sich zeigt, dass die Landkarte nicht genau genug findet.
- Kein Obsidian-MCP-Plugin und kein Microsoft-365-Connector als Zugriffsweg (siehe Lösungswege).
- Kein Mehrbenutzer-Server; der Konverter läuft lokal auf einem Windows-PC.

**Anti-Ziele (wäre ein Fehlschlag, auch wenn es technisch läuft)**
- Kapiteldateien so gross, dass der Agent wieder zehntausende Tokens pro Frage liest.
- Der Agent antwortet aus einer archivierten Version, weil Versionen nicht klar erkennbar sind.
- Halbfertige Dateien landen im SharePoint-Sync oder es entstehen Sync-Konflikte.
- Inhalte (v.a. Tabellen, Sicherheitshinweise) gehen bei der Umwandlung still verloren.

## 3. Rahmenbedingungen

- Windows-PC, Python. Ausgabe in einen lokal synchronisierten SharePoint/OneDrive-Ordner.
- Handbücher sind öffentlich: Senden an die Claude- oder OpenAI-API (Cloud) ist erlaubt. Kein lokales Sprachmodell nötig.
- Docling für PDF→Markdown (Tabellenerkennung an, Bilder referenziert statt Base64), wie in der Anleitung.
- PDFs bis ~1'000 Seiten: nie am Stück durch Docling, sondern vorher aufteilen.
- Der Agent (Claude Desktop/Cowork oder Claude Code) hat Lesezugriff auf den synchronisierten Ordner und kann Dateien öffnen und per Volltext durchsuchen.

## 4. Lösungswege (für den Zugriff des Agenten)

| Weg | Beschreibung | Abwägung |
|---|---|---|
| **A) Agent liest den Ordner direkt** ✅ gewählt | Agent folgt den Übersichtsdateien und nutzt Volltextsuche im lokal synchronisierten Ordner. | Kein Zusatz-Server, am sparsamsten mit Tokens, volle Kontrolle. Nur dort nutzbar, wo der Ordner synchronisiert ist; primär mit Claude. |
| B) Obsidian-Plugin mit MCP-Server | Agent nutzt Obsidian-Suche über ein Community-Plugin. | Obsidian muss bei jedem Benutzer laufen, Community-Plugins brauchen Wartung/IT-Freigabe. Bringt bei guter Struktur wenig gegenüber A. |
| C) Microsoft-365-Connector (Claude/ChatGPT) | Agent sucht über die SharePoint-Suche. | Ohne Installation für alle, auch ChatGPT. Suche gröber. |

Der Auftraggeber hat **A** gewählt. Weil B und C dieselben Dateien nutzen würden, bleibt ein späterer Wechsel oder Zusatz (z.B. C für breite Nutzung) ohne Umbau des Konverters möglich.

## 5. Entschiedene Punkte (das „Wie“)

### 5.1 Ablauf des Konverters
Wie in der Anleitung: **Pre-Split (PyMuPDF) → Docling → Nachbearbeitung → Export**, plus zwei neue Schritte:
- **Zusammenfassung:** Pro Kapitel-/Unterkapitel-Datei erzeugt die Claude-API 1–2 Sätze Zusammenfassung und 5–10 Stichworte (inkl. Synonyme, Fehlercodes, Bauteilnamen).
- **Bildbeschreibung:** Pro extrahiertem Bild eine Beschreibung per Claude-API, als Zitatblock direkt unter dem Bild-Link. Per Checkbox abschaltbar.

### 5.2 Grösse der Dateien
- Erste Aufteilung nach PDF-Lesezeichen Ebene 1 (Fallback laut Anleitung: 50-Seiten-Blöcke, danach Trennung an Hauptüberschriften).
- **Neu:** Ist eine Kapiteldatei grösser als ein Schwellwert, wird sie an der nächsten Überschriftenebene (z.B. 4.2) weiter aufgeteilt. Schwellwert konfigurierbar, Startwert ca. 8'000 Tokens (Annahme, wird mit echten Handbüchern justiert).
- Tabellen werden nie mitten in der Tabelle getrennt.

### 5.3 Ordnerstruktur und Landkarte für den Agenten
Pro Gerät kann es **mehrere Manuals** (z.B. Bedienungsanleitung, Serviceanleitung, Ersatzteilliste) in **Deutsch oder Englisch** geben, jeweils in mehreren Versionen. Jede Version liegt in einem eigenen Ordner (Entscheid Auftraggeber). Struktur:

```text
Handbuecher/
├── INDEX.md
└── XP200/
    ├── XP200_Uebersicht.md
    ├── Bedienungsanleitung_DE/
    │   ├── v1.0/  (manifest.json, XP200_Bedienungsanleitung_DE_v1.0_00_Index.md, Kapitel, assets/)
    │   └── v2.1/
    └── Serviceanleitung_EN/
        └── 2026-03/
```

- Neues Pflichtfeld in der Oberfläche: **Manual-Typ** (Auswahl bestehender Typen oder neuer Freitext, z.B. `Bedienungsanleitung`). Sprache ist bereits Pflichtfeld.
- `Handbuecher/INDEX.md`: alle Geräte mit Hersteller, Kurzbeschreibung und ihren Manuals (Typ, Sprache, aktive Version), Links zu den Geräte-Übersichten.
- `Handbuecher/<Gerät>/<Gerät>_Uebersicht.md`: alle Manuals und Versionen mit Sprache, Status, Link zum Versions-Index.
- `<Gerät>_<Manual>_<Sprache>_<Version>_00_Index.md`: alle Kapitel/Unterkapitel als Tabelle oder Liste mit Nummer, Titel, Link, Zusammenfassung, Stichworten, ungefährer Länge.
- `CLAUDE.md` (bzw. `AGENTS.md`) im Vault-Stamm: kurze Anweisung an den Agenten, z.B.: „Lies zuerst `Handbuecher/INDEX.md`. Verwende nur Versionen mit Status Aktiv, ausser der Benutzer nennt eine Version. Gibt es ein Manual in DE und EN, bevorzuge die Sprache der Frage. Öffne nur die Kapitel, die du brauchst. Nutze die Volltextsuche für Fehlercodes und Teilenummern. Nenne in der Antwort Gerät, Manual, Version und Kapitel.“
- Übersichtsdateien werden bei jedem Lauf **neu generiert**, nicht von Hand gepflegt.

### 5.4 Dateiformat
- Dateinamen: `<Gerät>_<Manual>_<Sprache>_<Version>_<Nr>_<Titel>.md` (z.B. `XP200_Bedienungsanleitung_DE_v2.1_04-2_Filterwechsel.md`), damit Namen im ganzen Vault eindeutig sind. Nur dateisystemsichere Zeichen.
- YAML-Frontmatter wie Anleitung, ergänzt um `manual_type`, `language`, `summary`, `keywords`, `parent` (übergeordnetes Kapitel) und `source_pages` (Seitenbereich im Original-PDF).
- Zusammenfassung in der Sprache des Manuals; Stichworte auf Deutsch **und** Englisch, damit die Volltextsuche in beiden Sprachen trifft *(Claudes Entscheid, Sprache ist laut Auftraggeber nicht wichtig)*.
- **Links als normale relative Markdown-Links**, nicht als Wikilinks: `[Kapitel 4.2](XP200_Bedienungsanleitung_DE_v2.1_04-2_Filterwechsel.md)`. Obsidian versteht sie ebenfalls; der Agent kann ihnen direkt als Pfad folgen. (Obsidian-Einstellung „Wikilinks verwenden“ aus.)
- Navigationszeile oben/unten (Index, vorheriges, nächstes Kapitel) und automatische Querverweise („siehe Kapitel 4.2“) wie in der Anleitung, aber als relative Links.

### 5.5 Bedienung
- Lokale Browser-Oberfläche mit **Streamlit** mit zwei Bereichen:
  - **Bestand** (Wunsch Auftraggeber): grobe Übersicht aller bereits vorhandenen Manuals im Zielordner, gelesen aus den Manifests, damit man vor dem Konvertieren sieht, was schon da ist. Als Tabelle mit Filter/Suche, z.B.:
    ```text
    Gerät   Hersteller  Manual               Sprache  Version  Status      Kapitel  Konvertiert
    XP200   Siemens     Bedienungsanleitung  DE       v2.1     Aktiv       14       2026-12-17
    XP200   Siemens     Bedienungsanleitung  DE       v1.0     Archiviert  12       2026-11-02
    XP200   Siemens     Serviceanleitung     EN       2026-03  Aktiv       22       2026-12-10
    ```
    Hier liegt auch die Aktion „Status ändern“ (5.7). Beim Erfassen eines neuen PDFs warnt die Oberfläche, wenn Gerät+Manual+Sprache+Version schon existiert.
  - **Konvertieren**: Felder und Ablauf wie Anleitung Abschnitt 2 (PDF-Upload, Zielordner, Pflicht-Metadaten inkl. Manual-Typ, Checkbox Bildbeschreibung, Fortschritt + Log). Gerätename und Manual-Typ als Auswahl aus dem Bestand oder neu, damit keine Schreibvarianten entstehen (`XP200` vs. `XP-200`).
- **Einstellungen** (Wunsch Auftraggeber): Der Benutzer wählt den KI-Anbieter **Claude oder ChatGPT** für die Bildbeschreibungen, mit Feld für den API-Schlüssel und das Modell (Vorgabe Claude `claude-opus-5-5`, ChatGPT `gpt-6.3-astra`). Derselbe Anbieter erstellt auch die Kapitel-Zusammenfassungen, damit nur ein Schlüssel nötig ist *(Claudes Entscheid)*.
- API-Schlüssel werden im Windows-Anmeldeinformationsspeicher abgelegt (Python `keyring`), nie im Vault; ohne gespeicherten Schlüssel gelten `ANTHROPIC_API_KEY` bzw. `OPENAI_API_KEY`.

### 5.6 Schreiben und Sync
- Wie Anleitung: alles zuerst in einen lokalen Temp-Ordner, am Ende komplett in den SharePoint-Ordner kopieren.
- Gleiche Gerät+Manual+Sprache+Version erneut konvertieren ersetzt den Versionsordner (nach Rückfrage in der Oberfläche).
- Mehrere Personen können konvertieren, aber selten gleichzeitig (Auftraggeber). Darum genügt eine einfache Sperrdatei im Vault während des Schreibens; ist sie vorhanden, wartet die Oberfläche bzw. meldet, wer gerade schreibt *(Claudes Entscheid)*.
- Zielordner ist zu Beginn leer; das Tool legt `Handbuecher/`, `INDEX.md` und `CLAUDE.md` selbst an.
- `.obsidian/` pro Benutzer lokal halten (siehe Anleitung Abschnitt 5).

### 5.7 Status und Versionen verwalten *(Claudes Entscheid)*
- Pro Version liegt eine kleine Manifest-Datei (`<Manual>_<Sprache>/<Version>/manifest.json`) mit Metadaten, Status und Kapitelliste. **Alle Übersichtsdateien werden aus den Manifests neu gebaut.**
- Die Oberfläche hat eine Aktion „Status ändern“ (ohne Neukonvertierung). Sie aktualisiert Manifest, Frontmatter der Kapitel und Übersichten.
- Wird eine Version auf „Aktiv“ gesetzt, schlägt die Oberfläche vor, die bisher aktive Version **desselben Manuals in derselben Sprache** auf „Archiviert“ zu setzen.

### 5.8 Lange Läufe und Scans *(Claudes Entscheid)*
- Ausgelegt auch für PCs ohne GPU: Verarbeitung pro Kapitel mit Zwischenstand, ein abgebrochener Lauf kann fortgesetzt werden.
- OCR für gescannte Seiten als Option in der Oberfläche (Docling OCR), standardmässig automatisch nur wo kein Textlayer vorhanden ist.

### 5.9 Voraussetzung beim Agenten-PC *(Claudes Entscheid)*
- Der Handbuch-Ordner muss in OneDrive auf „Immer auf diesem Gerät behalten“ stehen, sonst funktionieren Öffnen und Volltextsuche nicht zuverlässig. Gehört in die Einrichtungsanleitung.

## 6. Dem Builder überlassen
- Konkretes Claude-Modell pro Schritt (Zusammenfassung vs. Bildbeschreibung) und Kostenoptimierung (z.B. Batch, Caching). Modell konfigurierbar halten.
- Wie genau Kapitelgrenzen bei fehlenden Lesezeichen erkannt werden, solange die Grössenregel aus 5.2 eingehalten wird.
- Fehlerbehandlung bei API-Ausfällen (Wiederholen; Datei ohne Zusammenfassung markieren statt Abbruch).
- Projektstruktur, Tests, Logging.
- Ein kleines Prüfskript, das für ein konvertiertes Handbuch Kennzahlen ausgibt (Anzahl Dateien, grösste Datei in Tokens, Tabellen, Bilder ohne Beschreibung, kaputte Links).

## 7. Erfolgskontrolle
Mit 2–3 echten Handbüchern testen: 10 typische Fragen an Claude mit Zugriff auf den Ordner stellen und prüfen, ob (a) die Antwort stimmt, (b) die richtige Version verwendet wurde und (c) der Agent nur wenige Dateien geöffnet hat.
