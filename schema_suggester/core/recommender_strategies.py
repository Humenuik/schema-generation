"""Pluggable strategies for schema recommendation."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Protocol, Sequence

from schema_suggester.core.embedding import TypeSelector
from schema_suggester.core.html_features import FeatureSet, extract as extract_features
from schema_suggester.core.schema_filter import filter_candidates
from schema_suggester.core.typer import TypeCandidate, score_candidates


@dataclass
class CandidatePolicyResult:
    """Result of applying a policy to a candidate list."""

    candidates: List[TypeCandidate]
    rejected: List[Dict[str, Any]]


class FeatureExtractionStrategy(Protocol):
    """Strategy for extracting features from a raw HTML page."""

    def extract(self, html: str, *, url: str | None = None) -> FeatureSet:
        ...


class CandidateGenerationStrategy(Protocol):
    """Strategy for generating type candidates from features."""

    def generate(self, features: FeatureSet, *, top_k: int = 12) -> List[TypeCandidate]:
        ...


class CandidatePolicy(Protocol):
    """Policy that can reorder or filter candidates."""

    def apply(
        self,
        candidates: Sequence[TypeCandidate],
        *,
        features: FeatureSet,
        url: str | None,
    ) -> CandidatePolicyResult:
        ...


class HtmlFeatureExtractionStrategy:
    """Default feature extraction strategy backed by HTML heuristics."""

    def extract(self, html: str, *, url: str | None = None) -> FeatureSet:
        return extract_features(html, url=url)


class EmbeddingCandidateGenerationStrategy:
    """Default candidate generation using selector scoring."""

    def __init__(self, selector: TypeSelector) -> None:
        self.selector = selector

    def generate(self, features: FeatureSet, *, top_k: int = 12) -> List[TypeCandidate]:
        return score_candidates(features, self.selector, top_k=top_k)


class UrlPathFilterPolicy:
    """Filter candidates by URL path constraints."""

    def apply(
        self,
        candidates: Sequence[TypeCandidate],
        *,
        features: FeatureSet,
        url: str | None,
    ) -> CandidatePolicyResult:
        del features
        result = filter_candidates(candidates, url)
        return CandidatePolicyResult(candidates=result.accepted, rejected=result.rejected)


@dataclass(frozen=True)
class PageTypeRule:
    """Simple rule mapping page signals to schema type boosts."""

    flags: frozenset[str]
    boosts: Dict[str, float]


class PageTypeBoostPolicy:
    """Reorder candidates using page-type signal boosts."""

    RULES: tuple[PageTypeRule, ...] = (
        PageTypeRule(
            flags=frozenset({"has_price", "has_add_to_cart"}),
            boosts={"Product": 0.35, "Offer": 0.25, "AggregateOffer": 0.25, "ProductGroup": 0.25},
        ),
        PageTypeRule(
            flags=frozenset({"has_author", "has_date_published", "has_article_body"}),
            boosts={"BlogPosting": 0.35, "NewsArticle": 0.30, "Article": 0.25},
        ),
        PageTypeRule(
            flags=frozenset({"has_event_date"}),
            boosts={"Event": 0.35, "EventSeries": 0.30, "Festival": 0.30},
        ),
        PageTypeRule(
            flags=frozenset({"has_faq"}),
            boosts={"FAQPage": 0.35, "QAPage": 0.30},
        ),
        PageTypeRule(
            flags=frozenset({"has_ingredients", "has_instructions"}),
            boosts={"Recipe": 0.40},
        ),
        PageTypeRule(
            flags=frozenset({"has_address", "has_opening_hours"}),
            boosts={"LocalBusiness": 0.30, "Store": 0.25, "Restaurant": 0.25, "Organization": 0.10},
        ),
    )

    def apply(
        self,
        candidates: Sequence[TypeCandidate],
        *,
        features: FeatureSet,
        url: str | None,
    ) -> CandidatePolicyResult:
        del url
        boosts = self._collect_boosts(features)
        if not boosts:
            return CandidatePolicyResult(candidates=list(candidates), rejected=[])

        decorated: List[tuple[float, int, TypeCandidate]] = []
        for index, candidate in enumerate(candidates):
            boost_value = boosts.get(candidate.type, 0.0)
            why = list(candidate.why)
            if boost_value > 0:
                why.append(f"page-type policy boost +{boost_value:.2f}")
            adjusted_candidate = TypeCandidate(
                type=candidate.type,
                score=candidate.score,
                embedding_score=candidate.embedding_score,
                rerank_score=candidate.rerank_score,
                why=why,
            )
            decorated.append((candidate.score + boost_value, -index, adjusted_candidate))

        decorated.sort(key=lambda row: (row[0], row[1]), reverse=True)
        ordered = [row[2] for row in decorated]
        return CandidatePolicyResult(candidates=ordered, rejected=[])

    def _collect_boosts(self, features: FeatureSet) -> Dict[str, float]:
        boosts: Dict[str, float] = {}
        for rule in self.RULES:
            if not all(features.has(flag) for flag in rule.flags):
                continue
            for type_name, value in rule.boosts.items():
                boosts[type_name] = boosts.get(type_name, 0.0) + value
        return boosts
