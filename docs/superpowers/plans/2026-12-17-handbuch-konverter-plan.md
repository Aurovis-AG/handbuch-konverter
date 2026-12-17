> **Hinweis:** Planungsdokument vom 17.12.2026. Einzelne Angaben (z. B. Standardmodelle) wurden später geändert; massgebend ist das README.

# Handbuch-Konverter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A local Streamlit tool that turns large public device manuals (PDF) into small, summarized Markdown files plus "map" index files in a SharePoint-synced folder, so a Claude agent can find and read only the files it needs.

**Architecture:** A Python package `handbuch_konverter` with one module per pipeline step (split → Docling → size-split → Claude summaries/image descriptions → post-process → manifest → indexes → atomic export). The vault is rebuilt from per-version `manifest.json` files; the Streamlit app has two tabs (Bestand, Konvertieren). Docling and Claude sit behind small interfaces so all logic is testable with fakes.

**Tech Stack:** Python ≥3.11, PyMuPDF (`fitz`), `docling`, `anthropic` SDK (default `claude-opus-5-5`) and `openai` SDK Responses API (default `gpt-6.3-astra`), `keyring`, Streamlit, PyYAML, pytest.

**Spec:** [2026-12-17-handbuch-wissensdatenbank-design.md](2026-12-17-handbuch-wissensdatenbank-design.md) (and the original [pdf-zu-obsidian-anleitung.md](../pdf-zu-obsidian-anleitung.md)). UI text and generated Markdown are German.

## Global Constraints

- Runs on Windows; all paths via `pathlib`, no shell calls. Generated paths must stay below 240 characters total (Windows MAX_PATH with OneDrive prefix): titles in file names are truncated to 40 characters.
- File names only `[A-Za-z0-9._-]`; umlauts transliterated (ä→ae, ö→oe, ü→ue, ß→ss), everything else → `_`, repeated `_` collapsed.
- Folder layout: `<vault>/Handbuecher/<Gerät>/<Manual>_<Sprache>/<Version>/` with `assets/` and `manifest.json` inside.
- Chapter file: `<Gerät>_<Manual>_<Sprache>_<Version>_<Nr>_<Titel>.md`; sub-chapter number written with `-` (`04-2`); version index `..._00_Index.md`.
- Statuses exactly: `Aktiv`, `Archiviert`, `Entwurf`. Languages: `DE`, `EN`.
- Frontmatter keys: `device, manufacturer, manual_type, language, version, status, chapter_number, chapter_title, parent, source_pdf, source_pages, summary, keywords, created_at, tags`.
- Links are relative Markdown links, never `[[wikilinks]]`.
- Size split threshold default 8000 tokens (estimate: `len(text) / 4`), configurable. Tables are never split.
- Provider `claude` | `openai`, chosen in the app's Einstellungen; used for image descriptions and summaries. Models default `claude-opus-5-5` / `gpt-6.3-astra`, editable. API keys stored with `keyring` (service `HandbuchKonverter`, user = provider), fallback env `ANTHROPIC_API_KEY` / `OPENAI_API_KEY`; never written into the vault or settings file.
- All output is generated in a local temp dir and copied to the vault only at the end. A lock file `<vault>/Handbuecher/.lock` (JSON: user, host, started_at) guards writes.
- Summaries in the manual's language; keywords in DE and EN.

## Review Focus

1. **PDF without bookmarks** — expected: 50-page blocks, then split at top headings; never one giant file. (Test in Task 2 + Task 3.)
2. **Chapter titles with `/ : ? *`, umlauts, or 120 characters** — expected: valid, unique Windows file names under the path limit. (Test in Task 1.)
3. **Claude API fails mid-run (rate limit, network)** — expected: SDK retries; if still failing, the file is written with `summary: "(Zusammenfassung fehlt)"` and listed in the log, the run continues. (Test in Task 5 + Task 8.)
4. **"siehe Kapitel 9.9" where 9.9 does not exist** — expected: text left unchanged, no broken link. (Test in Task 6.)
5. **Re-converting an existing Gerät+Manual+Sprache+Version** — expected: old version folder fully replaced (no stale chapter files remain), other versions untouched. (Test in Task 8.)

---

### Task 1: Project skeleton, data models, naming

**Files:**
- Create: `pyproject.toml`, `src/handbuch_konverter/__init__.py`, `src/handbuch_konverter/models.py`, `src/handbuch_konverter/naming.py`
- Test: `tests/test_naming.py`

**Interfaces:**
- Produces:
  - `@dataclass DocMeta(device: str, manufacturer: str, manual_type: str, language: str, version: str, status: str, source_pdf: str)`; `DocMeta.key -> tuple[str,str,str,str]` (device, manual_type, language, version).
  - `@dataclass ChapterSpec(number: str, title: str, start_page: int, end_page: int)` (1-based, inclusive).
  - `@dataclass Chapter(number: str, title: str, markdown: str, source_pages: tuple[int,int], parent: str | None, summary: str = "", keywords: list[str] = field(default_factory=list))`.
  - `naming.safe(text: str, max_len: int | None = None) -> str`
  - `naming.version_dir(vault: Path, meta: DocMeta) -> Path`
  - `naming.prefix(meta: DocMeta) -> str` → `XP200_Bedienungsanleitung_DE_v2.1`
  - `naming.chapter_filename(meta: DocMeta, number: str, title: str) -> str` (number `4.2` → `04-2`; top-level numbers zero-padded to 2)
  - `naming.index_filename(meta: DocMeta) -> str`

- [ ] **Step 1: Write failing tests**

```python
def test_safe_transliterates_and_strips():
    assert safe("Wartung/Pflege: Übersicht?") == "Wartung_Pflege_Uebersicht"
def test_chapter_filename():
    m = DocMeta("XP200","Siemens","Bedienungsanleitung","DE","v2.1","Aktiv","a.pdf")
    assert chapter_filename(m, "4.2", "Filterwechsel") == "XP200_Bedienungsanleitung_DE_v2.1_04-2_Filterwechsel.md"
    assert chapter_filename(m, "1", "Sicherheit") == "XP200_Bedienungsanleitung_DE_v2.1_01_Sicherheit.md"
def test_long_title_truncated():
    m = DocMeta("XP200","S","Bedienungsanleitung","DE","v2.1","Aktiv","a.pdf")
    name = chapter_filename(m, "3", "A" * 120)
    assert len(name) <= len(prefix(m)) + 50
def test_version_dir(tmp_path):
    m = DocMeta("XP 200","S","Service Anleitung","EN","2026-03","Aktiv","a.pdf")
    assert version_dir(tmp_path, m) == tmp_path/"Handbuecher"/"XP_200"/"Service_Anleitung_EN"/"2026-03"
```

- [ ] **Step 2: Run** `pytest tests/test_naming.py -v` → FAIL (import error)
- [ ] **Step 3: Implement** models and naming per Global Constraints.
- [ ] **Step 4: Run** `pytest tests/test_naming.py -v` → PASS
- [ ] **Step 5: Commit** `git commit -m "Projektgerüst, Datenmodelle und Dateinamen"`

### Task 2: PDF pre-split (PyMuPDF)

**Files:**
- Create: `src/handbuch_konverter/splitter.py`
- Test: `tests/test_splitter.py`, `tests/conftest.py` (fixture `make_pdf(pages: int, toc: list | None, tables: bool, image: bool) -> Path` that builds PDFs with `fitz`)

**Interfaces:**
- Produces:
  - `read_chapters(pdf: Path, block_size: int = 50) -> tuple[list[ChapterSpec], bool]` — returns specs and `has_outline`. With outline: level-1 entries; pages before the first entry become chapter `"0"` titled `"Vorspann"` only if ≥1 page; numbers taken from a leading `\d+` in the bookmark title, else sequential. Without outline: blocks `B1..Bn` of `block_size` pages.
  - `split_pdf(pdf: Path, specs: list[ChapterSpec], out_dir: Path) -> list[Path]`

- [ ] **Step 1: Failing tests** — `test_outline_chapters` (PDF 30 pages, TOC level1 at p1 "1 Sicherheit", p5 "2 Installation", p20 "3 Wartung" → 3 specs, `end_page` 4/19/30); `test_no_outline_blocks` (120 pages, no TOC → 3 specs 1–50, 51–100, 101–120, `has_outline` False); `test_split_page_counts` (split files have 4/15/11 pages).
- [ ] **Step 2: Run** → FAIL
- [ ] **Step 3: Implement** with `fitz.open().get_toc()` and `insert_pdf(from_page, to_page)`.
- [ ] **Step 4: Run** → PASS
- [ ] **Step 5: Commit**

### Task 3: Size and heading split of Markdown

**Files:**
- Create: `src/handbuch_konverter/sectioning.py`
- Test: `tests/test_sectioning.py`

**Interfaces:**
- Produces:
  - `estimate_tokens(text: str) -> int` (= `len(text) // 4`)
  - `split_by_size(chapter: Chapter, max_tokens: int = 8000) -> list[Chapter]` — if under limit returns `[chapter]`; otherwise splits at the highest heading level below the chapter's own (`##`, then `###`), recursing; sub-chapter number from the heading's leading number (`4.2`) else `<parent>.<i>`; `parent` set to the chapter number; a block containing a Markdown table (lines starting with `|`) is never cut inside the table. If no heading exists, keep as one chapter (logged as oversized).
  - `split_by_headings(markdown: str, source_pages: tuple[int,int]) -> list[Chapter]` — for no-outline PDFs: concatenate blocks, then split at `#`/`##` top-level headings with a leading number.

- [ ] **Step 1: Failing tests** — `test_small_chapter_unchanged`; `test_large_chapter_split_at_h2` (chapter "4" with `## 4.1 A`, `## 4.2 Filterwechsel`, 40k chars → numbers `["4.1","4.2"]`, parent `"4"`); `test_table_never_split` (a 50-row table under one heading stays in one piece and its rows are all present); `test_split_by_headings_fallback` (`# 1 Sicherheit ... # 2 Installation` → 2 chapters).
- [ ] **Step 2–4:** run FAIL → implement → run PASS
- [ ] **Step 5: Commit**

### Task 4: Docling conversion wrapper

**Files:**
- Create: `src/handbuch_konverter/converter.py`
- Test: `tests/test_converter.py` (marked `@pytest.mark.slow`)

**Interfaces:**
- Produces:
  - `class PdfConverter(Protocol): def convert(self, pdf: Path, assets_dir: Path, image_prefix: str) -> tuple[str, list[Path]]`
  - `class DoclingPdfConverter(PdfConverter)` — `__init__(self, ocr: bool = True)`; pipeline options: `do_table_structure=True`, `generate_picture_images=True`, `images_scale=2.0`, OCR only where needed (Docling default), accelerator `AUTO`. Exports Markdown with `ImageRefMode.REFERENCED`, then moves images into `assets_dir` renamed `<image_prefix>_fig_<NN>.png` and rewrites the links to `assets/<name>`.
- Builder checks the current Docling API (`DocumentConverter`, `PdfPipelineOptions`, `save_as_markdown(..., image_mode=ImageRefMode.REFERENCED)`) against the installed version before coding.

- [ ] **Step 1: Failing test** `test_docling_table_and_image` — fixture PDF with a heading, a 3×3 table and one image → markdown contains `|` table rows with the cell texts, one `![...](assets/X_fig_01.png)` link, the file exists in `assets_dir`, no `data:image` in markdown.
- [ ] **Step 2–4:** FAIL → implement → PASS (`pytest -m slow tests/test_converter.py`)
- [ ] **Step 5: Commit**

### Task 5: Claude summaries and image descriptions

**Files:**
- Create: `src/handbuch_konverter/llm.py`, `src/handbuch_konverter/config.py`
- Test: `tests/test_llm.py`

**Interfaces:**
- Produces:
  - `@dataclass Summary(summary: str, keywords: list[str])`
  - `class Llm(Protocol): summarize(self, chapter: Chapter, meta: DocMeta) -> Summary; describe_image(self, image: Path, context: str, language: str) -> str`
  - `class ClaudeLlm(Llm)` — `__init__(self, model: str)`; `summarize` uses `client.messages.parse` with a Pydantic schema (`summary`: 1–2 sentences in the manual's language; `keywords_de`, `keywords_en`: 5–10 each incl. synonyms, error codes, part names) → `Summary(summary, keywords_de + keywords_en)` de-duplicated; `describe_image` sends the PNG as base64 image block plus ~500 chars of surrounding text, asks for a factual description (labels, connectors, values) in the manual's language. Read the skill's `python/claude-api/README.md` before coding (structured outputs, images, refusal handling, fallbacks).
  - `class OpenAiLlm(Llm)` — `__init__(self, model: str, api_key: str)`; `summarize` via `client.responses.parse(..., text_format=<Pydantic>)` → `output_parsed`; `describe_image` via `client.responses.create` with `input_text` + `input_image` (`image_url="data:image/png;base64,..."`) → `output_text`. Same prompts as Claude (shared constants).
  - `class FakeLlm(Llm)` — deterministic, for tests.
  - `make_llm(settings: Settings) -> Llm` picks the class by `settings.provider`; raises `LlmError("Kein API-Schlüssel für <Anbieter>")` when no key.
  - `config.py`: `@dataclass Settings(provider: str = "claude", claude_model: str = "claude-opus-5-5", openai_model: str = "gpt-6.3-astra", vault: str = "", max_tokens: int = 8000)`; `load_settings() / save_settings()` in `~/.handbuch_konverter/settings.json`; `get_api_key(provider) -> str | None` (keyring, then env); `set_api_key(provider, key)`.
  - On final API failure: `summarize` raises `LlmError`; callers handle it (Task 8).

- [ ] **Step 1: Failing tests** — `test_fake_llm_shape`; `test_claude_summarize_parses` and `test_openai_summarize_parses` with stubbed clients; `test_claude_failure_raises_llmerror` (stub raises `anthropic.APIConnectionError`) and the OpenAI equivalent; `test_make_llm_without_key_raises`; `test_settings_roundtrip` (key never appears in settings.json; keyring mocked); live tests skipped unless `HK_LIVE=1`.
- [ ] **Step 2–4:** FAIL → implement → PASS
- [ ] **Step 5: Commit**

### Task 6: Post-processing (frontmatter, navigation, cross-references, image text)

**Files:**
- Create: `src/handbuch_konverter/postprocess.py`
- Test: `tests/test_postprocess.py`

**Interfaces:**
- Consumes: `naming.chapter_filename`, `Chapter`, `DocMeta`.
- Produces:
  - `frontmatter(meta: DocMeta, ch: Chapter, created_at: str) -> str` (YAML via `yaml.safe_dump`, keys per Global Constraints, tags `[manual, <device>, <manual_type>, <lang lower>, <version with . → ->]`)
  - `nav_line(meta, chapters: list[Chapter], i: int) -> str` → `⬅️ [Inhaltsverzeichnis](<index>) | [Vorheriges: 3 Titel](<file>) | [Nächstes: 5 Titel](<file>) ➡️` (missing ends omitted)
  - `link_cross_refs(md: str, meta, number_to_file: dict[str, tuple[str, str]]) -> str` — patterns `(siehe|vgl\.|see)?\s*(Kapitel|Abschnitt|Chapter|Section)\s+(\d+(\.\d+)*)`; links to the most specific known number (exact, else its nearest existing parent file with `#` anchor of the heading); unknown numbers untouched; never touches text inside code blocks or existing links.
  - `insert_image_descriptions(md: str, descriptions: dict[str, str]) -> str` — after each `![..](assets/<name>)` line inserts `> **Bildbeschreibung:** <text>`.
  - `render_chapter(meta, chapters, i, created_at) -> str` = frontmatter + nav + `# <number> <title>` + body + nav.

- [ ] **Step 1: Failing tests** — frontmatter round-trips via `yaml.safe_load` with all keys; nav for first/last chapter; `test_cross_ref_known` (`siehe Kapitel 4.2` → `[siehe Kapitel 4.2](XP200_..._04-2_Filterwechsel.md)`); `test_cross_ref_unknown_untouched` (`Kapitel 9.9` unchanged); `test_cross_ref_inside_code_untouched`; image description inserted under the right image.
- [ ] **Step 2–4:** FAIL → implement → PASS
- [ ] **Step 5: Commit**

### Task 7: Manifest, index files, agent guide

**Files:**
- Create: `src/handbuch_konverter/manifest.py`, `src/handbuch_konverter/indexes.py`, `src/handbuch_konverter/templates/CLAUDE.md`
- Test: `tests/test_indexes.py`

**Interfaces:**
- Produces:
  - `@dataclass Manifest(meta: DocMeta, created_at: str, chapters: list[dict])` — each chapter dict: `number, title, file, summary, keywords, tokens, source_pages`; `Manifest.load(path) / .save(path)`; `find_manifests(vault: Path) -> list[tuple[Path, Manifest]]`.
  - `build_version_index(m: Manifest) -> str` — header with meta + table `| Nr | Kapitel | Zusammenfassung | Stichworte | ~Tokens |` with relative links.
  - `build_device_overview(device: str, ms: list[tuple[Path, Manifest]], device_dir: Path) -> str` — grouped by manual type + language, versions sorted, status shown, links to version indexes.
  - `build_root_index(ms, vault) -> str` — per device: manufacturer, list of manuals with language and active version; link to device overview.
  - `rebuild_all(vault: Path) -> None` — rewrites every version index, device overview, `Handbuecher/INDEX.md`, and writes `CLAUDE.md` and `AGENTS.md` (same text) at vault root from the template.
  - Template text (German) per design 5.3: read `Handbuecher/INDEX.md` first; only `status: Aktiv` unless a version is named; prefer the question's language when DE and EN exist; open only needed chapters, use full-text search for error codes and part numbers; cite device, manual, version, chapter.

- [ ] **Step 1: Failing tests** — two manifests for XP200 (Bedienungsanleitung DE v1.0 Archiviert, v2.1 Aktiv) + one Serviceanleitung EN → root index lists XP200 once with both manuals and active version `v2.1`; device overview shows 3 versions with statuses; version index has one table row per chapter with working relative links (assert linked files exist after writing); `CLAUDE.md` and `AGENTS.md` exist.
- [ ] **Step 2–4:** FAIL → implement → PASS
- [ ] **Step 5: Commit**

### Task 8: Conversion pipeline (temp dir, resume, lock, atomic export)

**Files:**
- Create: `src/handbuch_konverter/pipeline.py`, `src/handbuch_konverter/lock.py`
- Test: `tests/test_pipeline.py`

**Interfaces:**
- Consumes: Tasks 2–7.
- Produces:
  - `@dataclass Options(describe_images: bool = True, ocr: bool = True, max_tokens: int = 8000)`
  - `run_conversion(pdf: Path, meta: DocMeta, vault: Path, opts: Options, converter: PdfConverter, llm: Llm, progress: Callable[[float, str], None] = lambda p, m: None, work_root: Path | None = None) -> Path` (returns version dir).
    - Work dir `work_root/<safe key>/` (default `%LOCALAPPDATA%/HandbuchKonverter/work` or `~/.handbuch_konverter/work`); after each chapter writes `state.json`; a re-run with the same PDF (SHA-256) and meta skips finished chapters.
    - Per chapter: split → Docling → (fallback: `split_by_headings`) → `split_by_size` → summaries (on `LlmError`: `summary="(Zusammenfassung fehlt)"`, warning via `progress`) → image descriptions if enabled → render.
    - Export: acquire lock; copy into `<version_dir>.tmp`, then remove old `version_dir` and rename; `rebuild_all(vault)`; release lock; delete work dir.
  - `lock.acquire(vault: Path, timeout_s: int = 0) -> None` raises `LockedError(info: dict)`; `lock.release(vault)`; stale lock (>6 h) is overridden.
  - `exists(vault, meta) -> bool`

- [ ] **Step 1: Failing tests** (FakeLlm + `FakeConverter` returning canned markdown per chapter PDF):
  - `test_end_to_end_layout` — 3-chapter PDF → version dir has index, 3 chapter files, manifest, `assets/`; `INDEX.md` and `CLAUDE.md` exist.
  - `test_reconvert_replaces_only_that_version` — convert v1.0 (3 ch.) and v2.1, then re-convert v1.0 with 2 chapters → v1.0 has exactly 2 chapter files, v2.1 unchanged.
  - `test_llm_failure_marks_and_continues` — FakeLlm raising on chapter 2 → file exists with `(Zusammenfassung fehlt)`.
  - `test_resume_skips_done_chapters` — converter raises on chapter 3 first run; second run calls converter only for chapter 3.
  - `test_locked_vault_raises` — existing fresh lock → `LockedError`.
- [ ] **Step 2–4:** FAIL → implement → PASS
- [ ] **Step 5: Commit**

### Task 9: Inventory and status changes

**Files:**
- Create: `src/handbuch_konverter/inventory.py`
- Test: `tests/test_inventory.py`

**Interfaces:**
- Produces:
  - `inventory(vault: Path) -> list[dict]` — rows `device, manufacturer, manual_type, language, version, status, chapters, created_at, path`, sorted by device, manual, language, version.
  - `known_values(vault) -> dict[str, list[str]]` — distinct devices, manufacturers, manual types (for UI dropdowns).
  - `active_sibling(vault, meta: DocMeta) -> DocMeta | None` — other version with same device+manual+language and status `Aktiv`.
  - `change_status(vault, key: tuple, new_status: str) -> None` — under lock: updates manifest, rewrites `status:` in each chapter's frontmatter, `rebuild_all`.

- [ ] **Step 1: Failing tests** — inventory rows for 3 manifests; `active_sibling` finds v2.1 when activating v3.0; `change_status` to `Archiviert` updates manifest, every chapter frontmatter, and the root index no longer shows that version as active.
- [ ] **Step 2–4:** FAIL → implement → PASS
- [ ] **Step 5: Commit**

### Task 10: Streamlit app

**Files:**
- Create: `src/handbuch_konverter/app.py`, `start.bat`
- Test: `tests/test_app.py` (Streamlit `AppTest`)

**Interfaces:**
- Consumes: Tasks 7–9, `config.load()`.
- Behavior (German UI):
  - Sidebar: Zielordner (text input stored in `Settings.vault`; validated to exist).
  - Tab **Einstellungen**: radio „KI-Anbieter“ (Claude / ChatGPT), model text field per provider, password field „API-Schlüssel“ per provider (shows „gespeichert ✓“ when present, never the key), button „Speichern“, button „Verbindung testen“ (one tiny request).
  - Tabs in order Bestand, Konvertieren, Einstellungen.
  - Tab **Bestand**: `st.dataframe` of `inventory()` with a search box; select a row → status select + button „Status ändern“; if setting `Aktiv` and `active_sibling` exists, checkbox „<Version> archivieren“ (default on).
  - Tab **Konvertieren**: multi-file uploader (PDF); per file a form with Gerät (selectbox from `known_values` + „Neu…“), Hersteller, Manual-Typ (same pattern), Sprache (DE/EN), Version, Status; checkboxes „Bilder beschreiben (<aktueller Anbieter>)“, „OCR für gescannte Seiten“. Warning when `exists()`; requires confirming „Bestehende Version ersetzen“. Start button disabled until required fields filled. Progress bar + log area fed by `progress`; `LockedError` shows who is writing.
  - `start.bat`: activates `.venv` and runs `streamlit run src/handbuch_konverter/app.py`.

- [ ] **Step 1: Failing tests** — AppTest: with an empty temp vault the Bestand tab shows „Noch keine Handbücher“; with one manifest it shows one row; Start button disabled with empty Gerät; Einstellungen tab switching to ChatGPT and saving persists `provider == "openai"`.
- [ ] **Step 2–4:** FAIL → implement → PASS
- [ ] **Step 5: Commit**

### Task 11: Quality check, setup guide, real end-to-end run

**Files:**
- Create: `src/handbuch_konverter/check.py`, `README.md`, `config.example.toml`
- Test: `tests/test_check.py`

**Interfaces:**
- Produces: `check_version(version_dir: Path) -> dict` with `files, largest_tokens, oversized (list), tables, images, images_without_description, broken_links, missing_summaries`; CLI `python -m handbuch_konverter.check <version_dir>`.
- README (German): Windows install (Python 3.12, `py -m venv .venv`, `pip install -e .`), API key entry in the Einstellungen tab (where to get a Claude or OpenAI key), `start.bat`; OneDrive „Immer auf diesem Gerät behalten“ for the vault folder; Obsidian settings (Wikilinks aus, relative Links, `.obsidian` per user / config folder override); how to point Claude Desktop/Cowork/Claude Code at the folder; the test procedure from design §7.

- [ ] **Step 1: Failing tests** — `check_version` on a fixture dir with one broken link and one image without description reports exactly those.
- [ ] **Step 2–4:** FAIL → implement → PASS
- [ ] **Step 5: Real run** — convert a generated 300-page PDF with outline, tables and images through the real Docling + FakeLlm; then one live run with Claude on a small PDF (`HK_LIVE=1`). Expected: `check` reports 0 broken links, 0 oversized.
- [ ] **Step 6: Commit**

---

## Self-review notes
- Spec coverage: §5.1→T4/T5/T8, §5.2→T2/T3, §5.3→T7, §5.4→T1/T6, §5.5→T10, §5.6→T8, §5.7→T9, §5.8→T8/T4, §5.9 & §7→T11.
- Left to builder: exact prompts, Docling option names per installed version, logging format, caching/batching of Claude calls.
