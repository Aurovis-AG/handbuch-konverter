"""Einstellungen (Datei im Benutzerprofil) und API-Schlüssel (Windows-Anmeldeinformationsspeicher)."""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

import keyring

SETTINGS_DIR = Path.home() / ".handbuch_konverter"
KEYRING_SERVICE = "HandbuchKonverter"
PROVIDERS = {"claude": "Claude (Anthropic)", "openai": "ChatGPT (OpenAI)"}
OLD_DEFAULTS = {"claude-opus-5-5", "gpt-6.3-astra"}
ENV_KEYS = {"claude": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}


@dataclass
class Settings:
    provider: str = "claude"
    claude_model: str = "claude-haiku-5-5"
    openai_model: str = "gpt-6-luna"
    vault: str = ""
    max_tokens: int = 8000

    @property
    def model(self) -> str:
        return self.claude_model if self.provider == "claude" else self.openai_model


def _settings_file() -> Path:
    return SETTINGS_DIR / "settings.json"


def load_settings() -> Settings:
    try:
        data = json.loads(_settings_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Settings()
    known = {f.name for f in fields(Settings)}
    s = Settings(**{k: v for k, v in data.items() if k in known})
    # Frühere Standardmodelle (teuer) auf die neuen Standards umstellen; selbst gewählte bleiben.
    if s.claude_model in OLD_DEFAULTS:
        s.claude_model = Settings.claude_model
    if s.openai_model in OLD_DEFAULTS:
        s.openai_model = Settings.openai_model
    return s


def save_settings(s: Settings) -> None:
    SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
    _settings_file().write_text(json.dumps(asdict(s), indent=2, ensure_ascii=False), encoding="utf-8")


def get_api_key(provider: str) -> str | None:
    try:
        key = keyring.get_password(KEYRING_SERVICE, provider)
    except Exception:  # kein Keyring-Backend verfügbar
        key = None
    return key or os.environ.get(ENV_KEYS[provider]) or None


def set_api_key(provider: str, key: str) -> None:
    keyring.set_password(KEYRING_SERVICE, provider, key)
