"""Application configuration helpers."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional

import yaml

LOGGER = logging.getLogger(__name__)


@dataclass
class LLMSettings:
    """Configuration for the language model integration."""

    provider: str
    model_name: str
    endpoint: Optional[str] = None
    enabled: bool = False
    options: Dict[str, Any] = field(default_factory=dict)

    def base_url(self) -> Optional[str]:
        if not self.endpoint:
            return None
        return self.endpoint.rstrip("/")


@dataclass
class ModelSettings:
    embeddings: Dict[str, Any]
    llm: LLMSettings
    reranker: Dict[str, Any]


@dataclass
class Settings:
    models: ModelSettings
    source: Path
    raw: Dict[str, Any]


def load_settings(config_path: str | Path | None = None) -> Settings:
    path = _resolve_config_path(config_path)
    data: Dict[str, Any] = {}
    if path and path.exists():
        LOGGER.debug("Loading settings from %s", path)
        with path.open("r", encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
    else:
        LOGGER.warning("Models configuration file not found; using placeholders")
        data = _default_payload()
    models = data.get("models", {})
    settings = Settings(
        models=ModelSettings(
            embeddings=models.get("embeddings", {}),
            llm=_parse_llm_settings(models.get("llm", {})),
            reranker=models.get("reranker", {}),
        ),
        source=path if path else Path("<default>"),
        raw=data,
    )
    return settings


def dump_settings(settings: Settings) -> str:
    payload = {
        "models": {
            "embeddings": settings.models.embeddings,
            "llm": _llm_as_dict(settings.models.llm),
            "reranker": settings.models.reranker,
        }
    }
    return json.dumps(payload, indent=2)


def _resolve_config_path(config_path: str | Path | None) -> Path | None:
    if config_path:
        return Path(config_path).expanduser().resolve()
    env_path = os.getenv("SCHEMA_SUGGESTER_MODELS_CONFIG")
    if env_path:
        return Path(env_path).expanduser().resolve()
    default = Path.cwd() / "config" / "models.yaml"
    if default.exists():
        return default
    return None


def _parse_llm_settings(raw: Dict[str, Any]) -> LLMSettings:
    provider = raw.get("provider", "ollama")
    model_name = raw.get("model_name", "placeholder-llm")
    endpoint = raw.get("endpoint", "http://localhost:11434")
    enabled = bool(raw.get("enabled", False))
    extras = {key: value for key, value in raw.items() if key not in {"provider", "model_name", "endpoint", "enabled"}}
    return LLMSettings(
        provider=provider,
        model_name=model_name,
        endpoint=endpoint,
        enabled=enabled,
        options=extras,
    )


def _llm_as_dict(settings: LLMSettings) -> Dict[str, Any]:
    payload: Dict[str, Any] = {
        "provider": settings.provider,
        "model_name": settings.model_name,
        "endpoint": settings.endpoint,
        "enabled": settings.enabled,
    }
    payload.update(settings.options)
    return payload


def _default_payload() -> Dict[str, Any]:
    return {
        "models": {
            "embeddings": {
                "provider": "huggingface",
                "model_name": "placeholder-embedding",
            },
            "llm": {
                "provider": "ollama",
                "model_name": "placeholder-llm",
                "endpoint": "http://localhost:11434",
                "enabled": False,
            },
            "reranker": {
                "provider": "huggingface",
                "model_name": "placeholder-reranker",
            },
        }
    }
