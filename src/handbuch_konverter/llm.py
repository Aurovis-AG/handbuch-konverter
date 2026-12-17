"""KI-Anbindung (Claude oder ChatGPT) für Zusammenfassungen und Bildbeschreibungen."""
from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, ValidationError

from .models import Chapter, DocMeta

SUMMARY_SYSTEM = (
    "Du erstellst Metadaten für eine Wissensdatenbank aus Geräte-Handbüchern. Ein KI-Agent liest später "
    "nur eine Übersicht mit diesen Metadaten und entscheidet danach, welche Kapitel-Datei er öffnet. "
    "Schreibe die Zusammenfassung (1-2 Sätze, höchstens 50 Wörter, sachlich: was man in diesem Abschnitt "
    "findet) in der Sprache des Handbuchs. Gib 3-5 Stichworte auf Deutsch und 3-5 auf Englisch: die "
    "wichtigsten Fachbegriffe, Bauteilnamen, Fehlercodes, Parameter- und Teilenummern, die im Text vorkommen."
)
IMAGE_PROMPT = (
    "Beschreibe dieses Bild aus dem Handbuch '{title}' sachlich für jemanden, der das Bild nicht sehen kann. "
    "Nenne sichtbare Beschriftungen, Bauteile, Anschlüsse, Klemmen, Werte und Pfeile/Abläufe. "
    "Keine Einleitung, keine Vermutungen. Sprache: {language}. Höchstens 80 Wörter.\n\n"
    "Text um das Bild herum:\n{context}"
)
MAX_KEYWORDS = 10
# Modelle mit serverseitigem Ersatzmodell bei Ablehnungen (Haiku hat keines)
FALLBACK_MODELS = {"claude-fable-5-2", "claude-fable-5-1", "claude-opus-5-5", "claude-opus-5", "claude-sonnet-5-5"}
LANG_NAMES = {"DE": "Deutsch", "EN": "Englisch"}


class LlmError(Exception):
    pass


@dataclass
class Summary:
    summary: str
    keywords: list[str]


class SummarySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str
    keywords_de: list[str]
    keywords_en: list[str]

    def to_summary(self) -> Summary:
        seen: list[str] = []
        for k in self.keywords_de + self.keywords_en:
            k = k.strip()
            if k and k not in seen:
                seen.append(k)
        return Summary(self.summary.strip(), seen[:MAX_KEYWORDS])


class Llm(Protocol):
    def summarize(self, chapter: Chapter, meta: DocMeta) -> Summary: ...
    def describe_image(self, image: Path, context: str, language: str) -> str: ...


def _summary_user(chapter: Chapter, meta: DocMeta) -> str:
    return (f"Gerät: {meta.device} ({meta.manufacturer}), Handbuch: {meta.manual_type}, "
            f"Sprache: {LANG_NAMES.get(meta.language, meta.language)}\n"
            f"Abschnitt {chapter.number}: {chapter.title}\n\n{chapter.markdown}")


def _b64(image: Path) -> str:
    return base64.standard_b64encode(Path(image).read_bytes()).decode("ascii")


def _media_type(image: Path) -> str:
    return {".jpg": "image/jpeg", ".jpeg": "image/jpeg"}.get(Path(image).suffix.lower(), "image/png")


class ClaudeLlm:
    def __init__(self, model: str, api_key: str | None = None, client=None):
        if client is None:
            import anthropic
            client = (anthropic.Anthropic(api_key=api_key, max_retries=5) if api_key
                      else anthropic.Anthropic(max_retries=5))
        self.client, self.model = client, model

    def _text(self, **kw) -> str:
        import anthropic
        try:
            extra = ({"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
                     if self.model in FALLBACK_MODELS else {})
            resp = self.client.beta.messages.create(model=self.model, **extra, **kw)
        except anthropic.APIError as e:
            raise LlmError(f"Claude-API-Fehler: {e}") from e
        if resp.stop_reason == "refusal":
            raise LlmError("Claude hat die Anfrage abgelehnt.")
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text").strip()
        if not text:
            raise LlmError("Leere Antwort von Claude.")
        return text

    def summarize(self, chapter: Chapter, meta: DocMeta) -> Summary:
        text = self._text(
            max_tokens=4000, system=SUMMARY_SYSTEM,
            output_config={"effort": "low",
                           "format": {"type": "json_schema", "schema": SummarySchema.model_json_schema()}},
            messages=[{"role": "user", "content": _summary_user(chapter, meta)}])
        try:
            return SummarySchema.model_validate(json.loads(text)).to_summary()
        except (ValueError, ValidationError) as e:
            raise LlmError(f"Ungültige Antwort von Claude: {e}") from e

    def describe_image(self, image: Path, context: str, language: str) -> str:
        prompt = IMAGE_PROMPT.format(title=Path(image).stem, language=LANG_NAMES.get(language, language),
                                     context=context)
        return self._text(
            max_tokens=4000, output_config={"effort": "low"},
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": _media_type(image),
                                             "data": _b64(image)}},
                {"type": "text", "text": prompt}]}])


class OpenAiLlm:
    def __init__(self, model: str, api_key: str, client=None):
        if client is None:
            import openai
            client = openai.OpenAI(api_key=api_key)
        self.client, self.model = client, model

    def summarize(self, chapter: Chapter, meta: DocMeta) -> Summary:
        import openai
        try:
            resp = self.client.responses.parse(
                model=self.model, text_format=SummarySchema,
                input=[{"role": "system", "content": SUMMARY_SYSTEM},
                       {"role": "user", "content": _summary_user(chapter, meta)}])
        except openai.OpenAIError as e:
            raise LlmError(f"OpenAI-API-Fehler: {e}") from e
        except ValidationError as e:
            raise LlmError(f"Ungültige Antwort von OpenAI: {e}") from e
        if resp.output_parsed is None:
            raise LlmError("Keine gültige Antwort von OpenAI.")
        return resp.output_parsed.to_summary()

    def describe_image(self, image: Path, context: str, language: str) -> str:
        import openai
        prompt = IMAGE_PROMPT.format(title=Path(image).stem, language=LANG_NAMES.get(language, language),
                                     context=context)
        try:
            resp = self.client.responses.create(model=self.model, input=[{"role": "user", "content": [
                {"type": "input_text", "text": prompt},
                {"type": "input_image", "image_url": f"data:{_media_type(image)};base64,{_b64(image)}"}]}])
        except openai.OpenAIError as e:
            raise LlmError(f"OpenAI-API-Fehler: {e}") from e
        text = (resp.output_text or "").strip()
        if not text:
            raise LlmError("Leere Antwort von OpenAI.")
        return text


class FakeLlm:
    """Deterministische Attrappe für Tests und Läufe ohne KI."""

    def summarize(self, chapter: Chapter, meta: DocMeta) -> Summary:
        return Summary(f"Abschnitt {chapter.number} {chapter.title}.", [chapter.title, meta.device])

    def describe_image(self, image: Path, context: str, language: str) -> str:
        return f"Bild {Path(image).name}"


def make_llm(settings) -> Llm:
    from .config import PROVIDERS, get_api_key
    key = get_api_key(settings.provider)
    if not key:
        raise LlmError(f"Kein API-Schlüssel für {PROVIDERS[settings.provider]} hinterlegt (Einstellungen).")
    if settings.provider == "openai":
        return OpenAiLlm(settings.openai_model, api_key=key)
    return ClaudeLlm(settings.claude_model, api_key=key)
