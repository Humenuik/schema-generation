"""Higher-level helpers for LLM-assisted schema suggestions."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence

from schema_suggester.config import LLMSettings
from schema_suggester.core.html_features import FeatureSet
from schema_suggester.core.llm_client import (
    LLMClientError,
    OllamaClient,
    create_llm_client,
)
from schema_suggester.core.typer import TypeCandidate

LOGGER = logging.getLogger(__name__)


@dataclass
class TypeSuggestion:
    primary: str
    alternatives: List[str]
    confidence: float
    explanation: Optional[str] = None


class SchemaAssistant:
    """Coordinates LLM calls to validate schema predictions."""

    def __init__(self, client: Optional[OllamaClient], settings: LLMSettings) -> None:
        self._client = client
        self._settings = settings
        self.last_type_suggestion: Optional[TypeSuggestion] = None
        self.last_generated_description: Optional[str] = None

    @classmethod
    def from_settings(cls, settings: LLMSettings) -> "SchemaAssistant":
        client = create_llm_client(settings)
        return cls(client, settings)

    def active(self) -> bool:
        return self._client is not None

    def suggest_types(
        self,
        features: FeatureSet,
        candidates: Sequence[TypeCandidate],
        existing_types: Iterable[str],
    ) -> Optional[TypeSuggestion]:
        if not self.active():
            return None
        prompt = self._build_type_prompt(features, candidates, existing_types)
        try:
            response = self._client.generate(prompt)
        except LLMClientError as exc:  # pragma: no cover - network failures
            LOGGER.warning("LLM type suggestion failed: %s", exc)
            return None
        suggestion = self._parse_type_response(response.text)
        if suggestion:
            self.last_type_suggestion = suggestion
        else:
            LOGGER.debug("LLM type response could not be parsed: %s", response.text)
        return suggestion

    def generate_description(self, features: FeatureSet) -> Optional[str]:
        if not self.active():
            return None
        prompt = self._build_description_prompt(features)
        try:
            response = self._client.generate(prompt)
        except LLMClientError as exc:  # pragma: no cover - network failures
            LOGGER.warning("LLM description generation failed: %s", exc)
            return None
        text = response.text.strip().replace("\n", " ")
        if text:
            self.last_generated_description = text
        return text or None

    # Internal helpers -----------------------------------------------------

    def _build_type_prompt(
        self,
        features: FeatureSet,
        candidates: Sequence[TypeCandidate],
        existing_types: Iterable[str],
    ) -> str:
        candidate_lines = [
            (
                f"- {cand.type} (combined_score={cand.score:.3f}, "
                f"embedding={cand.embedding_score:.3f}, rerank={cand.rerank_score:.3f}; why={'; '.join(cand.why)})"
            )
            for cand in candidates[:10]
        ]
        text_sample = (features.text or "")[:1000]
        existing = ", ".join(sorted(set(existing_types))) or "<none>"
        return (
            "You are validating schema.org type recommendations. "
            "Given the page information below, choose the best primary type to ADD (not already present) and up to three alternatives. "
            "Only select types that make sense. Return JSON with fields primary, alternatives (array), confidence (0-1), explanation."
            "\nExisting types: "
            f"{existing}\n"
            f"Title: {features.title or '<none>'}\n"
            f"Description: {features.description or '<none>'}\n"
            f"Signals: {'; '.join(features.signals) if features.signals else '<none>'}\n"
            f"Candidate evidence:\n" + "\n".join(candidate_lines) + "\n"
            f"Content sample: {text_sample}\n"
            "Return only JSON."
        )

    def _build_description_prompt(self, features: FeatureSet) -> str:
        text_sample = (features.text or "")[:1200]
        return (
            "Write a concise 25-40 word marketing description for this page suitable for schema.org Product description. "
            "Do not fabricate values.\n"
            f"Title: {features.title or '<none>'}\n"
            f"Existing description: {features.description or '<none>'}\n"
            f"Key signals: {', '.join(features.signals)}\n"
            f"Content sample: {text_sample}\n"
            "Return plain text without quotes."
        )

    @staticmethod
    def _parse_type_response(text: str) -> Optional[TypeSuggestion]:
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            try:
                start = text.index("{")
                end = text.rindex("}") + 1
            except ValueError:
                return None
            fragment = text[start:end]
            try:
                data = json.loads(fragment)
            except json.JSONDecodeError:
                return None
        primary = data.get("primary")
        if not isinstance(primary, str) or not primary.strip():
            return None
        alt_raw = data.get("alternatives", [])
        if isinstance(alt_raw, str):
            alternatives = [item.strip() for item in alt_raw.split(",") if item.strip()]
        elif isinstance(alt_raw, list):
            alternatives = [str(item).strip() for item in alt_raw if str(item).strip()]
        else:
            alternatives = []
        confidence = data.get("confidence", 0.6)
        try:
            confidence = float(confidence)
        except (TypeError, ValueError):
            confidence = 0.6
        explanation = data.get("explanation")
        if explanation and not isinstance(explanation, str):
            explanation = None
        return TypeSuggestion(
            primary=primary.strip(),
            alternatives=[alt for alt in alternatives if alt],
            confidence=max(0.0, min(confidence, 1.0)),
            explanation=explanation.strip() if explanation else None,
        )
