import json
import os
from types import SimpleNamespace

import anthropic
import httpx
import openai
import pytest

from handbuch_konverter import config
from handbuch_konverter.llm import (ClaudeLlm, FakeLlm, LlmError, OpenAiLlm, Summary, make_llm)
from handbuch_konverter.models import Chapter, DocMeta

META = DocMeta("XP200", "Siemens", "Bedienungsanleitung", "DE", "v2.1", "Aktiv", "a.pdf")
CH = Chapter("4.2", "Filterwechsel", "Filter ausbauen, Fehler E12 quittieren.", (10, 12))


def test_fake_llm_shape(tmp_path):
    s = FakeLlm().summarize(CH, META)
    assert isinstance(s, Summary) and s.summary and s.keywords
    img = tmp_path / "a.png"
    img.write_bytes(b"x")
    assert FakeLlm().describe_image(img, "ctx", "DE")


class _ClaudeStub:
    def __init__(self, payload=None, exc=None):
        self.payload, self.exc, self.calls = payload, exc, []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        if self.exc:
            raise self.exc
        return SimpleNamespace(stop_reason="end_turn",
                               content=[SimpleNamespace(type="text", text=json.dumps(self.payload))])


def test_claude_summarize_parses():
    stub = _ClaudeStub({"summary": "Filterwechsel am XP200.", "keywords_de": ["Filter", "E12"],
                        "keywords_en": ["filter", "E12"]})
    s = ClaudeLlm("claude-opus-5-5", client=stub).summarize(CH, META)
    assert s.summary == "Filterwechsel am XP200."
    assert s.keywords == ["Filter", "E12", "filter"]
    assert stub.calls[0]["model"] == "claude-opus-5-5"
    assert stub.calls[0]["fallbacks"] == "default"


def test_claude_describe_image_sends_png(tmp_path):
    img = tmp_path / "a.png"
    img.write_bytes(b"\x89PNG")
    stub = _ClaudeStub()
    stub._create = lambda **kw: (stub.calls.append(kw), SimpleNamespace(
        stop_reason="end_turn", content=[SimpleNamespace(type="text", text="Klemmleiste X1")]))[1]
    stub.beta = SimpleNamespace(messages=SimpleNamespace(create=stub._create))
    assert ClaudeLlm("m", client=stub).describe_image(img, "Kontext", "DE") == "Klemmleiste X1"
    blocks = stub.calls[0]["messages"][0]["content"]
    assert blocks[0]["type"] == "image" and blocks[0]["source"]["media_type"] == "image/png"


def test_claude_failure_raises_llmerror():
    req = httpx.Request("POST", "https://api.anthropic.com")
    stub = _ClaudeStub(exc=anthropic.APIConnectionError(request=req))
    with pytest.raises(LlmError):
        ClaudeLlm("m", client=stub).summarize(CH, META)


class _OpenAiStub:
    def __init__(self, parsed=None, text=None, exc=None):
        self.parsed, self.text, self.exc, self.calls = parsed, text, exc, []
        self.responses = SimpleNamespace(parse=self._call, create=self._call)

    def _call(self, **kw):
        self.calls.append(kw)
        if self.exc:
            raise self.exc
        return SimpleNamespace(output_parsed=self.parsed, output_text=self.text)


def test_openai_summarize_parses():
    from handbuch_konverter.llm import SummarySchema
    stub = _OpenAiStub(parsed=SummarySchema(summary="S", keywords_de=["Filter"], keywords_en=["filter"]))
    s = OpenAiLlm("gpt-6.3-astra", api_key="k", client=stub).summarize(CH, META)
    assert s == Summary("S", ["Filter", "filter"])
    assert stub.calls[0]["model"] == "gpt-6.3-astra"


def test_openai_describe_image(tmp_path):
    img = tmp_path / "a.png"
    img.write_bytes(b"\x89PNG")
    stub = _OpenAiStub(text="Schaltplan")
    assert OpenAiLlm("m", api_key="k", client=stub).describe_image(img, "ctx", "EN") == "Schaltplan"
    content = stub.calls[0]["input"][0]["content"]
    assert any(c["type"] == "input_image" and c["image_url"].startswith("data:image/png;base64,") for c in content)


def test_openai_failure_raises_llmerror():
    req = httpx.Request("POST", "https://api.openai.com")
    stub = _OpenAiStub(exc=openai.APIConnectionError(request=req))
    with pytest.raises(LlmError):
        OpenAiLlm("m", api_key="k", client=stub).summarize(CH, META)


@pytest.fixture
def fake_keyring(monkeypatch, tmp_path):
    store = {}
    monkeypatch.setattr(config.keyring, "get_password", lambda s, u: store.get((s, u)))
    monkeypatch.setattr(config.keyring, "set_password", lambda s, u, p: store.__setitem__((s, u), p))
    monkeypatch.setattr(config, "SETTINGS_DIR", tmp_path / "cfg")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    return store


def test_make_llm_without_key_raises(fake_keyring):
    with pytest.raises(LlmError, match="Kein API-Schlüssel"):
        make_llm(config.Settings(provider="openai"))


def test_make_llm_picks_provider(fake_keyring):
    config.set_api_key("openai", "sk-test")
    assert isinstance(make_llm(config.Settings(provider="openai")), OpenAiLlm)
    config.set_api_key("claude", "sk-ant-test")
    assert isinstance(make_llm(config.Settings(provider="claude")), ClaudeLlm)


def test_settings_roundtrip_without_key(fake_keyring):
    s = config.Settings(provider="openai", vault="C:/Vault")
    config.save_settings(s)
    config.set_api_key("openai", "geheim-123")
    assert config.load_settings() == s
    text = (config.SETTINGS_DIR / "settings.json").read_text(encoding="utf-8")
    assert "geheim-123" not in text
    assert config.get_api_key("openai") == "geheim-123"


def test_env_key_fallback(fake_keyring, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "envkey")
    assert config.get_api_key("claude") == "envkey"


@pytest.mark.live
def test_live_summary():
    s = make_llm(config.load_settings()).summarize(CH, META)
    assert s.summary


def test_openai_validation_error_becomes_llmerror():
    from pydantic import ValidationError
    from handbuch_konverter.llm import SummarySchema
    try:
        SummarySchema.model_validate({"summary": 1})
    except ValidationError as e:
        err = e
    stub = _OpenAiStub(exc=err)
    with pytest.raises(LlmError):
        OpenAiLlm("m", api_key="k", client=stub).summarize(CH, META)


def test_haiku_runs_without_fallback_parameter():
    stub = _ClaudeStub({"summary": "x", "keywords_de": [], "keywords_en": []})
    ClaudeLlm("claude-haiku-5-5", client=stub).summarize(CH, META)
    assert "fallbacks" not in stub.calls[0] and "betas" not in stub.calls[0]


def test_keywords_are_capped():
    stub = _ClaudeStub({"summary": "x", "keywords_de": [f"de{i}" for i in range(8)],
                        "keywords_en": [f"en{i}" for i in range(8)]})
    assert len(ClaudeLlm("claude-haiku-5-5", client=stub).summarize(CH, META).keywords) == 10


def test_old_default_models_are_upgraded(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SETTINGS_DIR", tmp_path)
    (tmp_path / "settings.json").write_text(json.dumps(
        {"claude_model": "claude-opus-5-5", "openai_model": "gpt-6.3-astra", "vault": "X"}), encoding="utf-8")
    s = config.load_settings()
    assert (s.claude_model, s.openai_model, s.vault) == ("claude-haiku-5-5", "gpt-6-luna", "X")
    (tmp_path / "settings.json").write_text(json.dumps({"claude_model": "claude-sonnet-5-5"}), encoding="utf-8")
    assert config.load_settings().claude_model == "claude-sonnet-5-5"
