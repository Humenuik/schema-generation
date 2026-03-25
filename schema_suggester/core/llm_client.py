"""LLM client adapters."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from typing import Any, Dict, Optional

import requests

from schema_suggester.config import LLMSettings

LOGGER = logging.getLogger(__name__)


class LLMClientError(RuntimeError):
    """Raised when the LLM backend cannot fulfil a request."""


@dataclass
class LLMResponse:
    text: str
    raw: Dict[str, Any]


class OllamaClient:
    """Thin HTTP client around the Ollama REST API."""

    def __init__(self, settings: LLMSettings, timeout: float = 20.0) -> None:
        if settings.provider.lower() != "ollama":
            raise ValueError("OllamaClient requires provider='ollama'")
        if not settings.base_url():
            raise ValueError("Ollama endpoint missing")
        self.settings = settings
        self._timeout = timeout

    def generate(self, prompt: str, *, system: Optional[str] = None) -> LLMResponse:
        """Generate text for the given prompt using /api/generate."""
        url = f"{self.settings.base_url()}/api/generate"
        payload: Dict[str, Any] = {
            "model": self.settings.model_name,
            "prompt": prompt,
            "stream": False,
        }
        if system:
            payload["system"] = system
        if self.settings.options.get("options"):
            payload["options"] = self.settings.options["options"]
        try:
            response = requests.post(url, json=payload, timeout=self._timeout)
        except requests.RequestException as exc:  # pragma: no cover - network failure
            raise LLMClientError(f"Failed to reach Ollama endpoint: {exc}") from exc
        if response.status_code >= 400:
            raise LLMClientError(f"Ollama request failed with status {response.status_code}: {response.text}")
        try:
            data = response.json()
        except json.JSONDecodeError as exc:  # pragma: no cover - invalid backend response
            raise LLMClientError("Ollama returned invalid JSON") from exc
        text = data.get("response") or data.get("output")
        if not text:
            raise LLMClientError("Ollama response missing 'response' field")
        return LLMResponse(text=text.strip(), raw=data)


def create_llm_client(settings: LLMSettings) -> Optional[OllamaClient]:
    if not settings.enabled:
        LOGGER.debug("LLM disabled via configuration")
        return None
    try:
        return OllamaClient(settings)
    except ValueError as exc:
        LOGGER.warning("Unable to initialise LLM client: %s", exc)
        return None
