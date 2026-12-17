# Technische Spezifikation: PDF-zu-Obsidian Konverter-Tool


## 1. Zielsetzung

Entwicklung einer lokalen Desktop-/Web-Anwendung mit grafischer Benutzeroberfläche (GUI), die umfangreiche Gerätehandbücher (PDFs bis zu 1.000 Seiten inkl. Tabellen und Bildern) mithilfe von **Docling** in kapitelweise strukturierte Markdown-Dateien zerlegt. Die Ausgabe erfolgt direkt in eine Obsidian-kompatible Ordnerstruktur (inkl. Versionierung und Metadaten) auf einem synchronisierten SharePoint-Ordner, um eine unternehmensweite Wissensdatenbank für Mitarbeiter und LLMs aufzubauen.

---

## 2. Benutzeroberfläche (GUI) & Eingabeparameter

Für die GUI eignet sich **Streamlit** oder **Gradio** (schnelle lokale Browser-Oberfläche in Python) oder **CustomTkinter** (native Desktop-App).

**Erforderliche Eingabefelder & Steuerelemente:**

1. **PDF-Upload:** Drag-&-Drop-Feld für eine oder mehrere PDF-Dateien.
2. **Zielverzeichnis (Output-Ordner):** Ordnerauswahl-Dialog (zeigt auf den lokal synchronisierten SharePoint-Ordner des Obsidian Vaults).
3. **Metadaten-Formular (Pflichtfelder vor Start):**
   - `Gerätename / Modell` (z. B. `Pumpe_XP200`)
   - `Hersteller` (z. B. `Siemens`)
   - `Dokument-Version` (z. B. `v1.0`, `v2.1` oder `2026-03`)
   - `Sprache` (z. B. `DE`, `EN`)
   - `Status` (Dropdown: `Aktiv`, `Archiviert`, `Entwurf`)
4. **Optionale Checkbox:** „Bilder durch Vision-LLM beschreiben lassen“ (für bessere LLM-Suchbarkeit).
5. **Fortschrittsanzeige:** Progress-Bar pro Kapitel + Log-Fenster (wichtig bei Handbüchern mit bis zu 1.000 Seiten).

---

## 3. Verarbeitungs-Pipeline (Backend-Workflow)

```text
[PDF + Metadaten]
       │
       ▼
1. Pre-Splitting (PyMuPDF) ──► PDF anhand Bookmarks in Kapitel-PDFs teilen
       │
       ▼
2. Parsing (Docling) ────────► Kapitel einzeln parsen (Tabellen + Bilder)
       │
       ▼
3. Post-Processing ──────────► YAML-Header, Obsidian Wikilinks, Bild-Pfade
       │
       ▼
4. Export ───────────────────► Speichern in SharePoint / Obsidian Vault
```

### Schritt 1: PDF-Vorverarbeitung (Kapitel-Splitting)

Verarbeite kein 1.000-Seiten-PDF am Stück durch Docling – das frisst extrem viel RAM/VRAM und führt zu Fehlern bei der Kapitelhierarchie.

- **Tool:** `PyMuPDF` (`fitz`) oder `pypdf`
- **Logik:** Lese das Inhaltsverzeichnis (PDF-Bookmarks / Outline, Ebene 1) aus und schneide das Gesamt-PDF vorab in temporäre Einzel-PDFs pro Kapitel.
- **Fallback (falls keine Bookmarks existieren):** Teile das PDF in Blöcke à 50 Seiten und trenne das resultierende Markdown nach dem Export anhand der Hauptüberschriften (`#` / `##`) auseinander.

### Schritt 2: Konvertierung mit Docling

Ein reines Text-LLM kann keine PNGs lesen – es benötigt Textbeschreibungen an der richtigen Stelle im Dokument sowie sauber referenzierte Bilddateien statt Base64-Blöcken.

- **Tool:** `docling`
- **Konfiguration:**
  - Tabellen-Erkennung aktivieren (`do_table_structure = True`).
  - Bilder als separate Dateien in einem `assets/`-Ordner extrahieren (`ImageRefMode.REFERENCED` gemäß Docling Figure Export), damit keine riesigen Base64-Blöcke im Markdown entstehen.
  - GPU-Beschleunigung (CUDA/MPS) automatisch nutzen, falls vorhanden, sonst CPU.
  - **Optional (Vision-LLM-Integration):** Extrahierte Bilder (oder direkt die Seitenbilder über Doclings VLM-Pipeline) an ein Vision-Modell senden (z. B. GPT-4o, Claude oder lokal `Qwen2.5-VL` über Ollama/API) und die generierte Bildbeschreibung als Zitatblock direkt unter den Bild-Link im Markdown schreiben:
    ```markdown
    > **Bildbeschreibung:** Anschlussbelegung Klemmleiste X1...
    ```

### Schritt 3: Obsidian-Formatierung & Verknüpfung (Post-Processing)

Damit Obsidian und ein angeschlossenes LLM die Dateien sauber verknüpfen, Querverweise verstehen und Versionen unterscheiden können, müssen folgende Regeln greifen:

- **Eindeutige Dateinamen (Wichtig für Obsidian):**
  Da Obsidian Links standardmäßig global über den Dateinamen auflöst, darf Kapitel 1 von Version 1.0 nicht genauso heißen wie Kapitel 1 von Version 2.0.
  - **Schema:** `<Gerät>_<Version>_<KapitelNr>_<Kapiteltitel>.md`
  - **Beispiel:** `XP200_v2.1_01_Sicherheit.md`

- **YAML-Frontmatter (Obsidian Properties):**
  Jede Markdown-Datei erhält am Anfang einen einheitlichen YAML-Block für Metadaten und Filterung:

```yaml
---
device: "XP200"
manufacturer: "Siemens"
version: "v2.1"
status: "Aktiv"
chapter_number: 1
chapter_title: "Sicherheitshinweise"
source_pdf: "Handbuch_XP200_2026.pdf"
created_at: "2026-12-17"
tags:
  - manual
  - XP200
  - v2-1
---
```

- **Obsidian-Verknüpfungen (`[[Wikilinks]]`):**
  - Am Anfang und Ende jedes Kapitels wird eine Navigationsleiste eingefügt:
    ```markdown
    ⬅️ [[XP200_v2.1_00_Index|Inhaltsverzeichnis]] | Nächstes Kapitel: [[XP200_v2.1_02_Installation|2. Installation]] ➡️
    ```
  - **Querverweise im Text:** Ein Python-Skript ersetzt Muster wie `siehe Kapitel 4.2` oder `Abschnitt 7` automatisch durch echte Verlinkungen, z. B.:
    `siehe [[XP200_v2.1_04_Wartung#4.2 Filterwechsel|Kapitel 4.2]]`
  - **Master-Index (`00_Index.md`):** Generiert pro Version eine Übersichtsdatei mit verlinktem Inhaltsverzeichnis aller Kapitel.

---

## 4. Ordnerstruktur im SharePoint / Obsidian Vault

Das Tool legt im gewählten Zielordner automatisch folgende Struktur an:

```text
SharePoint_Obsidian_Vault/
└── Handbuecher/
    └── XP200/                                  # Geräte-Ordner
        ├── XP200_Uebersicht.md                 # Verlinkt alle verfügbaren Versionen
        ├── v1.0/                               # Version 1.0 (z.B. Status: Archiviert)
        │   ├── XP200_v1.0_00_Index.md
        │   ├── XP200_v1.0_01_Sicherheit.md
        │   ├── XP200_v1.0_02_Installation.md
        │   └── assets/
        │       └── XP200_v1.0_fig_01.png
        └── v2.1/                               # Version 2.1 (Status: Aktiv)
            ├── XP200_v2.1_00_Index.md
            ├── XP200_v2.1_01_Sicherheit.md
            ├── XP200_v2.1_02_Installation.md
            └── assets/
                └── XP200_v2.1_fig_01.png
```

---

## 5. Wichtige Hinweise für SharePoint, Obsidian & LLM (Best Practices)

- **SharePoint Sync-Konflikte vermeiden:**
  Im Obsidian-Ordner `.obsidian/` legt Obsidian lokale Workspace-Dateien (`workspace.json`) ab. Wenn mehrere Mitarbeiter gleichzeitig den SharePoint-Ordner öffnen, entstehen sonst Sync-Konflikte.
  - *Lösung:* Über `.gitignore`, die SharePoint-Sync-Einstellungen oder in Obsidian unter *„Config folder override“* sicherstellen, dass jeder Benutzer seine lokalen UI-Einstellungen getrennt hält bzw. nur der Content-Ordner synchronisiert wird.
- **Atomares Schreiben:**
  Das Tool sollte die Markdown-Dateien und Bilder zuerst vollständig in einem lokalen Temp-Ordner generieren und erst am Ende komplett in den SharePoint-Ordner kopieren. So wird verhindert, dass OneDrive/SharePoint während des Schreibvorgangs halbfertige Dateien synchronisiert.
- **LLM-Integration in Obsidian:**
  Über die YAML-Properties (`status: "Aktiv"`, `version: "v2.1"`) können Mitarbeiter in Obsidian mittels **Dataview** oder LLM-Plugins (z. B. **Copilot** oder **Smart Connections**) gezielt nur nach aktiven Versionen suchen und veraltete Handbücher ausschließen.
- **Strukturiertes Chunking (bei zusätzlicher Vektordatenbank / RAG):**
  Falls die Daten zusätzlich in eine eigene Vektordatenbank geladen werden, empfiehlt sich Doclings integrierter **HybridChunker** statt eines harten Zeichen-Splits. Dieser zerschneidet keine Tabellen mitten in der Zeile und hängt jedem Chunk automatisch den vollständigen Überschriften-Pfad an (z. B. `Gerät XYZ > 4. Wartung > 4.2 Filterwechsel`).

---

