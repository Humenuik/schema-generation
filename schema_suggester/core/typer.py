"""Type scoring utilities based on embeddings."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Set

from schema_suggester.core.embedding import RankedCandidate, TypeSelector
from schema_suggester.core.html_features import FeatureSet


@dataclass
class TypeCandidate:
    type: str
    score: float
    embedding_score: float
    rerank_score: float
    why: List[str]


def score_candidates(
    features: FeatureSet,
    selector: TypeSelector,
    top_k: int = 10,
) -> List[TypeCandidate]:
    ranked = selector.select(features, top_k=top_k)
    return [
        TypeCandidate(
            type=item.name,
            score=item.final_score,
            embedding_score=item.embedding_score,
            rerank_score=item.rerank_score,
            why=item.why,
        )
        for item in ranked
    ]


def choose_types(
    candidates: Sequence[TypeCandidate],
    existing: Iterable[str] | None = None,
    max_alternatives: int = 3,
) -> tuple[Optional[str], List[str]]:
    existing_set: Set[str] = set(existing or [])
    filtered = [cand for cand in candidates if cand.type not in existing_set]
    if not filtered:
        return None, []
    primary = filtered[0].type
    alts: List[str] = []
    for cand in filtered[1:]:
        if cand.type == primary:
            continue
        alts.append(cand.type)
        if len(alts) >= max_alternatives:
            break
    return primary, alts
