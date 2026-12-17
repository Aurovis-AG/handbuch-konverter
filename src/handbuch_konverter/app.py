"""Streamlit-Oberfläche des Handbuch-Konverters. Start: streamlit run app.py"""
from __future__ import annotations

import tempfile
from importlib import resources
from pathlib import Path

import pandas as pd
import streamlit as st

from handbuch_konverter import config, folder_dialog, gpu
from handbuch_konverter.inventory import active_sibling, change_status, inventory, known_values
from handbuch_konverter.llm import LlmError, Summary, make_llm
from handbuch_konverter.lock import LockedError
from handbuch_konverter.models import LANGUAGES, STATUSES, Chapter, DocMeta
from handbuch_konverter.pipeline import Options, exists, last_report, run_conversion
from handbuch_konverter.validation import missing_fields, path_problem

def _vault_ok(settings: config.Settings) -> bool:
    return bool(settings.vault) and Path(settings.vault).is_dir()


LOGO = str(resources.files("handbuch_konverter").joinpath("assets/aurovis_logo.jpg"))


def _choose_vault(settings: config.Settings) -> None:
    path = folder_dialog.pick_folder(settings.vault)
    if path:
        settings.vault = path
        config.save_settings(settings)
        st.session_state["vault"] = path
    else:
        st.session_state["pick_failed"] = True


@st.cache_resource(show_spinner=False)
def _device() -> str:
    return gpu.device_label()


def sidebar(settings: config.Settings) -> None:
    st.sidebar.image(LOGO, width="stretch")
    st.sidebar.title("Handbuch-Konverter")
    st.session_state.setdefault("vault", settings.vault)
    vault = st.sidebar.text_input("Zielordner (Vault, z. B. SharePoint-Ordner)", key="vault")
    st.sidebar.button("📁 Ordner wählen …", key="pick_vault", on_click=_choose_vault, args=(settings,),
                      width="stretch")
    if st.session_state.pop("pick_failed", False):
        st.sidebar.info("Kein Ordner gewählt. Der Pfad kann auch oben eingetippt werden.")
    if vault != settings.vault:
        settings.vault = vault.strip()
        config.save_settings(settings)
    if not _vault_ok(settings):
        st.sidebar.warning("Zielordner nicht gefunden. Bitte einen bestehenden Ordner angeben.")
    st.sidebar.caption(f"KI-Anbieter: {config.PROVIDERS[settings.provider]} · Modell: {settings.model}")
    st.sidebar.caption(f"Docling rechnet auf: {_device()}")


def tab_bestand(settings: config.Settings) -> None:
    if not _vault_ok(settings):
        st.warning("Bitte zuerst links einen gültigen Zielordner angeben.")
        return
    rows = inventory(Path(settings.vault))
    if not rows:
        st.info("Noch keine Handbücher vorhanden. Im Tab „Konvertieren“ das erste PDF hinzufügen.")
        return
    query = st.text_input("Suchen (Gerät, Hersteller, Manual, Version …)", key="search").strip().lower()
    if query:
        rows = [r for r in rows if query in " ".join(str(v) for v in r.values()).lower()]
    df = pd.DataFrame(rows).rename(columns={
        "device": "Gerät", "manufacturer": "Hersteller", "manual_type": "Manual", "language": "Sprache",
        "version": "Version", "status": "Status", "chapters": "Dateien", "created_at": "Konvertiert",
        "path": "Ordner"})
    st.dataframe(df, hide_index=True, use_container_width=True)

    st.subheader("Status ändern")
    labels = {f"{r['device']} · {r['manual_type']} ({r['language']}) · {r['version']} [{r['status']}]": r
              for r in rows}
    choice = st.selectbox("Handbuch", list(labels), key="status_target")
    row = labels[choice]
    new_status = st.selectbox("Neuer Status", STATUSES, index=STATUSES.index(row["status"]), key="new_status")
    meta = DocMeta(row["device"], row["manufacturer"], row["manual_type"], row["language"], row["version"],
                   new_status, "")
    sibling = active_sibling(Path(settings.vault), meta) if new_status == "Aktiv" else None
    archive = sibling is not None and st.checkbox(
        f"Bisher aktive Version {sibling.version} auf „Archiviert“ setzen", value=True, key="archive_sibling")
    if st.button("Status ändern", key="change_status"):
        try:
            change_status(Path(settings.vault), meta.key, new_status)
            if archive:
                change_status(Path(settings.vault), sibling.key, "Archiviert")
            st.success("Status geändert.")
            st.rerun()
        except LockedError as e:
            st.error(str(e))


def _pick(label: str, options: list[str], key: str) -> str:
    return st.selectbox(label, options, index=None, accept_new_options=True, key=key,
                        placeholder="Auswählen oder neu eingeben") or ""


def tab_konvertieren(settings: config.Settings) -> None:
    if not _vault_ok(settings):
        st.warning("Bitte zuerst links einen gültigen Zielordner angeben.")
        return
    vault = Path(settings.vault)
    known = known_values(vault)
    files = st.file_uploader("PDF-Handbücher", type=["pdf"], accept_multiple_files=True, key="uploads")
    provider = config.PROVIDERS[settings.provider]
    c1, c2 = st.columns(2)
    describe = c1.checkbox(f"Bilder beschreiben ({provider})", value=True, key="describe",
                           help="Icons und kleine Symbole werden automatisch übersprungen.")
    ocr = c2.checkbox("Gescanntes PDF (OCR, deutlich langsamer)", value=False, key="ocr",
                      help="Nur nötig, wenn sich der Text im PDF nicht markieren lässt.")
    for n, f in enumerate(files or []):
        with st.expander(f"📄 {f.name}", expanded=True):
            a, b, c = st.columns(3)
            form = {
                "device": _pick("Gerät / Modell", known["devices"], f"dev_{n}"),
                "manufacturer": _pick("Hersteller", known["manufacturers"], f"man_{n}"),
                "manual_type": _pick("Manual-Typ", sorted(set(known["manual_types"]) | {
                    "Bedienungsanleitung", "Serviceanleitung", "Ersatzteilliste"}), f"typ_{n}"),
            }
            form["language"] = a.radio("Sprache", LANGUAGES, horizontal=True, key=f"lang_{n}")
            form["version"] = b.text_input("Version (z. B. v2.1 oder 2026-03)", key=f"ver_{n}").strip()
            form["status"] = c.selectbox("Status", STATUSES, key=f"stat_{n}")
            missing = missing_fields(form)
            meta = DocMeta(form["device"].strip(), form["manufacturer"].strip(), form["manual_type"].strip(),
                           form["language"], form["version"], form["status"], f.name) if not missing else None
            replace_ok = True
            too_long = path_problem(vault, meta) if meta else None
            if too_long:
                st.error(too_long)
            if meta and exists(vault, meta):
                st.warning("Diese Version existiert bereits im Zielordner.")
                replace_ok = st.checkbox("Bestehende Version ersetzen", key=f"replace_{n}")
            sibling = active_sibling(vault, meta) if meta and meta.status == "Aktiv" else None
            archive = sibling is not None and st.checkbox(
                f"Bisher aktive Version {sibling.version} danach archivieren", value=True, key=f"arch_{n}")
            if missing:
                st.caption("Noch auszufüllen: " + ", ".join(missing))
            if st.button("Konvertieren", key=f"start_{n}", disabled=bool(missing) or not replace_ok or bool(too_long),
                         type="primary"):
                _convert(f, meta, vault, settings, Options(describe, ocr, settings.max_tokens), sibling if archive else None)


def _convert(upload, meta: DocMeta, vault: Path, settings: config.Settings, opts: Options, archive_meta) -> None:
    try:
        llm = make_llm(settings)
    except LlmError as e:
        st.error(f"{e} Bitte im Tab „Einstellungen“ einen API-Schlüssel hinterlegen.")
        return
    from handbuch_konverter.converter import DoclingPdfConverter
    bar = st.progress(0.0, text="Starte …")
    log_box = st.empty()
    lines: list[str] = []

    def progress(p: float, msg: str) -> None:
        bar.progress(min(max(p, 0.0), 1.0), text=msg)
        lines.append(msg)
        log_box.code("\n".join(lines[-15:]))

    with tempfile.TemporaryDirectory() as tmp:
        pdf = Path(tmp) / upload.name
        pdf.write_bytes(upload.getbuffer())
        try:
            target = run_conversion(pdf, meta, vault, opts, DoclingPdfConverter(ocr=opts.ocr), llm, progress)
            if archive_meta:
                change_status(vault, archive_meta.key, "Archiviert")
            report = last_report()
            if report and not report.ok:
                st.warning(f"Fertig, aber unvollständig: {len(report.missing_summaries)} Zusammenfassung(en) und "
                           f"{len(report.missing_images)} Bildbeschreibung(en) fehlen. Nochmals „Konvertieren“ (mit Häkchen „Bestehende Version ersetzen“) "
                           f"mit denselben Angaben ergänzt nur die Lücken. Protokoll: {report.log_file}")
            else:
                st.success(f"Fertig: {target}")
        except LockedError as e:
            st.error(f"{e} Bitte später erneut versuchen; bereits umgewandelte Kapitel bleiben erhalten.")
        except Exception as e:  # Anzeige für den Benutzer; Zwischenstand bleibt für Fortsetzung
            st.error(f"Abbruch: {e}. Ein erneuter Start mit denselben Angaben setzt beim letzten Kapitel fort.")


def tab_einstellungen(settings: config.Settings) -> None:
    st.subheader("KI-Anbieter")
    provider = st.radio("Für Bildbeschreibungen und Zusammenfassungen verwenden:", list(config.PROVIDERS),
                        index=list(config.PROVIDERS).index(settings.provider),
                        format_func=config.PROVIDERS.get, key="provider", horizontal=True)
    c1, c2 = st.columns(2)
    claude_model = c1.text_input("Claude-Modell", value=settings.claude_model, key="claude_model")
    openai_model = c2.text_input("ChatGPT-Modell", value=settings.openai_model, key="openai_model")
    keys = {}
    for col, p in ((c1, "claude"), (c2, "openai")):
        has = bool(config.get_api_key(p))
        keys[p] = col.text_input(f"API-Schlüssel {config.PROVIDERS[p]}", type="password", key=f"key_{p}",
                                 placeholder="gespeichert ✓ (leer lassen = behalten)" if has else "noch keiner")
    st.caption("Schlüssel werden im Windows-Anmeldeinformationsspeicher abgelegt, nicht in einer Datei. "
               "Claude: console.anthropic.com → API Keys · ChatGPT: platform.openai.com → API keys")
    max_tokens = st.number_input("Maximale Grösse pro Datei (Tokens)", 1000, 50000, settings.max_tokens, 1000,
                                 key="max_tokens")
    b1, b2 = st.columns(2)
    if b1.button("Speichern", key="save_settings", type="primary"):
        settings.provider, settings.claude_model, settings.openai_model = provider, claude_model.strip(), openai_model.strip()
        settings.max_tokens = int(max_tokens)
        config.save_settings(settings)
        for p, k in keys.items():
            if k.strip():
                config.set_api_key(p, k.strip())
        st.success("Einstellungen gespeichert.")
    if b2.button("Verbindung testen", key="test_connection"):
        try:
            s: Summary = make_llm(settings).summarize(
                Chapter("1", "Test", "Pumpe XP200: Filter alle 6 Monate wechseln.", (1, 1)),
                DocMeta("Test", "Test", "Test", "DE", "1", "Entwurf", "test.pdf"))
            st.success(f"Verbindung ok ({config.PROVIDERS[settings.provider]}): {s.summary}")
        except LlmError as e:
            st.error(str(e))


def main() -> None:
    st.set_page_config(page_title="Aurovis Handbuch-Konverter", page_icon="📚", layout="wide")
    settings = config.load_settings()
    sidebar(settings)
    t1, t2, t3 = st.tabs(["Bestand", "Konvertieren", "Einstellungen"])
    with t1:
        tab_bestand(settings)
    with t2:
        tab_konvertieren(settings)
    with t3:
        tab_einstellungen(settings)


main()
