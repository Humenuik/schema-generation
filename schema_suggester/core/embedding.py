"""Embedding utilities for schema ranking."""
from __future__ import annotations

import hashlib
import logging
import math
import re
from dataclasses import dataclass
from typing import Dict, Iterable, List, Sequence, Set, Tuple

import numpy as np
from rapidfuzz import fuzz

from schema_suggester.core.schema_graph import SchemaGraph, SchemaType
from schema_suggester.core.html_features import FeatureSet

LOGGER = logging.getLogger(__name__)

try:  # pragma: no cover - optional dependency
    from sentence_transformers import SentenceTransformer
except ImportError:  # pragma: no cover - handled via fallback
    SentenceTransformer = None  # type: ignore[assignment]


TOKEN_RE = re.compile(r"[A-Za-z0-9]{2,}")
STOP_TOKENS = {"action", "actions", "page", "pages", "schema", "org", "http", "https", "www", "add"}
DEFAULT_MODEL_NAME = "sentence-transformers/all-MiniLM-L6-v2"
FALLBACK_DIMENSION = 512


class EmbeddingModel:
    """Lightweight wrapper around a sentence embedding model."""

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name or DEFAULT_MODEL_NAME
        self._kind = "hashed"
        self._dim = FALLBACK_DIMENSION
        self._model = None
        if SentenceTransformer is not None:
            try:  # pragma: no cover - heavy model load
                self._model = SentenceTransformer(self.model_name)
                self._dim = int(self._model.get_sentence_embedding_dimension())
                self._kind = "transformer"
                LOGGER.info("Loaded embedding model %s (dim=%s)", self.model_name, self._dim)
            except Exception as exc:  # pragma: no cover - runtime failure
                LOGGER.warning("Failed to load sentence transformer '%s': %s; falling back to hashed embeddings", self.model_name, exc)
        else:
            LOGGER.debug("sentence-transformers not installed; using hashed embeddings")

    @property
    def dimension(self) -> int:
        return self._dim

    @property
    def kind(self) -> str:
        return self._kind

    def encode(self, texts: Sequence[str] | str) -> np.ndarray:
        """Encode one or many texts into dense vectors."""
        if isinstance(texts, str):
            return self._encode_single(texts)
        if self._kind == "transformer" and self._model is not None:  # pragma: no cover - heavy
            return self._model.encode(list(texts), convert_to_numpy=True, normalize_embeddings=False)
        vectors = [self._encode_hashed(text) for text in texts]
        return np.stack(vectors, axis=0)

    def _encode_single(self, text: str) -> np.ndarray:
        if self._kind == "transformer" and self._model is not None:  # pragma: no cover - heavy
            return self._model.encode([text], convert_to_numpy=True, normalize_embeddings=False)[0]
        return self._encode_hashed(text)

    def _encode_hashed(self, text: str) -> np.ndarray:
        vec = np.zeros(self._dim, dtype=float)
        for token in TOKEN_RE.findall(text.lower()):
            bucket = int.from_bytes(hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest(), "big") % self._dim
            vec[bucket] += 1.0
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec /= norm
        return vec


class TypeEmbeddingIndex:
    """Embeds all Schema.org types for similarity search."""

    def __init__(self, graph: SchemaGraph, embedder: EmbeddingModel) -> None:
        self.graph = graph
        self.embedder = embedder
        self.type_names: List[str] = []
        self._matrix: np.ndarray | None = None
        self._norms: np.ndarray | None = None
        self._type_terms: Dict[str, Set[str]] = {}
        self._build_index()

    def _build_index(self) -> None:
        types: List[SchemaType] = sorted(self.graph.types.values(), key=lambda node: node.name)
        self.type_names = [node.name for node in types]
        texts = [self._compose_type_text(node) for node in types]
        if self.embedder.kind == "transformer":
            if not texts:
                self._matrix = np.zeros((0, self.embedder.dimension))
                self._norms = np.ones(0)
                return
            matrix = self.embedder.encode(texts)
            if matrix.ndim == 1:
                matrix = matrix.reshape(1, -1)
            norms = np.linalg.norm(matrix, axis=1)
            norms = np.where(norms == 0, 1.0, norms)
            self._matrix = matrix / norms[:, None]
            self._norms = norms
        else:
            self._matrix = None
            self._norms = None
            for node in types:
                tokens = _type_terms(node.name)
                if node.description:
                    tokens.update(token.lower() for token in TOKEN_RE.findall(node.description))
                for prop in list(sorted(node.properties))[:25]:
                    tokens.update(_type_terms(prop))
                self._type_terms[node.name] = tokens

    def embed_document(self, text: str) -> Tuple[np.ndarray, float]:
        vector = self.embedder.encode(text)
        if vector.ndim > 1:
            vector = vector[0]
        norm = np.linalg.norm(vector)
        if norm == 0:
            norm = 1.0
        return vector / norm, norm

    def search(self, vector: np.ndarray, top_k: int = 10) -> List[Tuple[str, float]]:
        if self.embedder.kind != "transformer":
            raise RuntimeError("Embedding search requires transformer embeddings")
        if self._matrix is None or self._matrix.shape[0] == 0:
            return []
        sims = self._matrix @ vector
        top_k = min(top_k, len(self.type_names))
        if top_k <= 0:
            return []
        idx = np.argpartition(sims, -top_k)[-top_k:]
        sorted_idx = idx[np.argsort(sims[idx])[::-1]]
        return [(self.type_names[i], float(sims[i])) for i in sorted_idx]

    def search_terms(self, terms: Set[str], top_k: int = 10) -> List[Tuple[str, float]]:
        results: List[Tuple[str, float]] = []
        for name, tokens in self._type_terms.items():
            if not tokens:
                continue
            overlap = len(tokens & terms) / len(tokens)
            fuzz_score = max((fuzz.partial_ratio(name.lower(), term) for term in terms), default=0) / 100.0
            score = max(overlap, fuzz_score * 0.8 + overlap * 0.2)
            if score > 0:
                results.append((name, float(score)))
        results.sort(key=lambda item: item[1], reverse=True)
        return results[:top_k]

    @staticmethod
    def _compose_type_text(node: SchemaType) -> str:
        parts = [node.name]
        if node.description:
            parts.append(node.description)
        if node.properties:
            parts.append(" ".join(sorted(node.properties)))
        return "\n".join(parts)


@dataclass
class RankedCandidate:
    name: str
    embedding_score: float
    rerank_score: float
    final_score: float
    why: List[str]


class SimpleReranker:
    """Lexical reranker that boosts embedding matches."""

    def __init__(self, weight: float = 0.2) -> None:
        self.weight = weight

    def score(self, candidate: str, features: FeatureSet) -> float:
        candidate_lower = candidate.lower()
        type_terms = _type_terms(candidate_lower)
        feature_terms = _feature_terms(features)
        if not feature_terms:
            return 0.0
        overlap = len(type_terms & feature_terms) / max(len(type_terms), 1)
        best_fuzz = max((fuzz.partial_ratio(candidate_lower, term) for term in feature_terms), default=0) / 100.0
        return 0.6 * best_fuzz + 0.4 * overlap


def _type_terms(name: str) -> Set[str]:
    expanded = re.sub(r'(?<!^)(?=[A-Z])', ' ', name)
    return {token.lower() for token in TOKEN_RE.findall(expanded)} or {name.lower()}


def _feature_terms(features: FeatureSet) -> Set[str]:
    terms: Set[str] = {token.lower() for token in features.tokens if token.lower() not in STOP_TOKENS}
    for text in (features.title, features.description):
        if text:
            terms.update(token.lower() for token in TOKEN_RE.findall(text) if token.lower() not in STOP_TOKENS)
    for signal in features.signals:
        terms.update(token.lower() for token in TOKEN_RE.findall(signal) if token.lower() not in STOP_TOKENS)
    if not terms and features.text:
        terms.update(token.lower() for token in TOKEN_RE.findall(features.text) if token.lower() not in STOP_TOKENS)
    return terms


class TypeSelector:
    """Ranks schema types using embeddings followed by lexical reranking."""

    def __init__(self, index: TypeEmbeddingIndex, reranker: SimpleReranker | None = None) -> None:
        self.index = index
        self.reranker = reranker or SimpleReranker()

    def select(self, features: FeatureSet, top_k: int = 10) -> List[RankedCandidate]:
        ranked: List[RankedCandidate] = []
        seen: set[str] = set()
        if self.index.embedder.kind == "transformer":
            document_text = self._compose_document_text(features)
            vector, _ = self.index.embed_document(document_text)
            embedding_hits = self.index.search(vector, top_k=max(top_k * 3, 10))
        else:
            terms = _feature_terms(features)
            embedding_hits = self.index.search_terms(terms, top_k=max(top_k * 3, 10))
        for name, embed_score in embedding_hits:
            if name in seen:
                continue
            seen.add(name)
            rerank_score = self.reranker.score(name, features)
            final = embed_score * (1 - self.reranker.weight) + rerank_score * self.reranker.weight
            ranked.append(
                RankedCandidate(
                    name=name,
                    embedding_score=embed_score,
                    rerank_score=rerank_score,
                    final_score=final,
                    why=[
                        f"embedding similarity {embed_score:.3f}",
                        f"lexical similarity {rerank_score:.3f}",
                    ],
                )
            )
        ranked.sort(key=lambda item: item.final_score, reverse=True)
        return ranked[:top_k]

    @staticmethod
    def _compose_document_text(features: FeatureSet) -> str:
        parts = [
            features.title or "",
            features.description or "",
            " ".join(features.signals),
            " ".join(features.tokens[:200]),
            (features.text or "")[:1500],
        ]
        return "\n".join(part for part in parts if part)
