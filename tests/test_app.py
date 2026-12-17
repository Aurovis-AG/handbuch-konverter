from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from handbuch_konverter import config, gpu
from tests.test_inventory import setup as fill_vault

APP = str(Path(__file__).parents[1] / "src" / "handbuch_konverter" / "app.py")


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SETTINGS_DIR", tmp_path / "cfg")
    monkeypatch.setattr(gpu, "device_label", lambda: "GPU (Test)")
    store = {}
    monkeypatch.setattr(config.keyring, "get_password", lambda s, u: store.get((s, u)))
    monkeypatch.setattr(config.keyring, "set_password", lambda s, u, p: store.__setitem__((s, u), p))
    vault = tmp_path / "vault"
    vault.mkdir()
    config.save_settings(config.Settings(vault=str(vault)))
    return vault, store


def run():
    at = AppTest.from_file(APP, default_timeout=30)
    at.run()
    assert not at.exception, at.exception
    return at


def test_empty_vault_shows_hint(env):
    at = run()
    assert any("Noch keine Handbücher" in i.value for i in at.info)


def test_inventory_shows_rows(env):
    vault, _ = env
    fill_vault(vault)
    at = run()
    assert len(at.dataframe[0].value) == 3


def test_settings_switch_to_chatgpt_persists_and_stores_key(env):
    _, store = env
    at = run()
    at.radio(key="provider").set_value("openai")
    at.text_input(key="key_openai").input("sk-test-123")
    at.button(key="save_settings").click().run()
    assert config.load_settings().provider == "openai"
    assert store[("HandbuchKonverter", "openai")] == "sk-test-123"
    assert "sk-test-123" not in (config.SETTINGS_DIR / "settings.json").read_text(encoding="utf-8")


def test_missing_vault_shows_warning(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SETTINGS_DIR", tmp_path / "cfg")
    config.save_settings(config.Settings(vault=str(tmp_path / "gibtsnicht")))
    at = run()
    assert any("Zielordner" in w.value for w in at.warning)


def test_start_blocked_while_device_empty():
    from handbuch_konverter.validation import missing_fields
    form = {"device": "", "manufacturer": "Siemens", "manual_type": "Bedienungsanleitung", "language": "DE",
            "version": "v1", "status": "Aktiv"}
    assert missing_fields(form) == ["Gerät / Modell"]
    assert missing_fields({**form, "device": "XP200"}) == []


def test_start_script_disables_email_prompt():
    text = (Path(__file__).parents[1] / "start.bat").read_text()
    assert "--server.showEmailPrompt false" in text


def test_path_problem_for_deep_vault():
    from handbuch_konverter.models import DocMeta
    from handbuch_konverter.validation import path_problem
    m = DocMeta("XP200", "S", "Bedienungsanleitung", "DE", "v1", "Aktiv", "a.pdf")
    assert path_problem(Path("C:/Vault"), m) is None
    msg = path_problem(Path("C:/" + "tief/" * 40), m)
    assert msg and "zu lang" in msg


def test_start_script_falls_back_to_python_and_stops_on_errors():
    text = (Path(__file__).parents[1] / "start.bat").read_text()
    assert "python -m venv" in text or "%PY% -m venv" in text
    assert "where python" in text  # Microsoft-Store-Python ohne py-Launcher
    assert "pause" in text and "exit /b 1" in text


def test_pick_folder_button_sets_vault(env, monkeypatch, tmp_path):
    from handbuch_konverter import folder_dialog
    chosen = tmp_path / "gewaehlt"
    chosen.mkdir()
    monkeypatch.setattr(folder_dialog, "pick_folder", lambda initial="": str(chosen))
    at = run()
    at.button(key="pick_vault").click().run()
    assert not at.exception
    assert config.load_settings().vault == str(chosen)
    assert at.text_input(key="vault").value == str(chosen)


def test_logo_shipped_with_package():
    from importlib import resources
    assert resources.files("handbuch_konverter").joinpath("assets/aurovis_logo.jpg").is_file()


def test_sidebar_shows_device(env):
    at = run()
    assert any("Docling rechnet auf: GPU (Test)" in c.value for c in at.sidebar.caption)
