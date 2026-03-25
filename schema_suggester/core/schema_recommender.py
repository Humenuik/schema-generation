"""Schema type recommendation workflow."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from schema_suggester.core.embedding import TypeSelector
from schema_suggester.core.llm import SchemaAssistant, TypeSuggestion
from schema_suggester.core.html_features import FeatureSet
from schema_suggester.core.recommender_strategies import (
    CandidateGenerationStrategy,
    CandidatePolicy,
    EmbeddingCandidateGenerationStrategy,
    FeatureExtractionStrategy,
    HtmlFeatureExtractionStrategy,
    PageTypeBoostPolicy,
    UrlPathFilterPolicy,
)
from schema_suggester.core.typer import TypeCandidate, choose_types


@dataclass
class SchemaRecommendation:
    """Result of schema type recommendation for a single page."""

    features: FeatureSet
    candidates: List[TypeCandidate]
    filtered_out: List[Dict[str, Any]]
    existing_types: List[str]
    recommended_types: List[str]
    primary_type: Optional[str]
    alternative_types: List[str]
    confidence: float
    llm_suggestion: Optional[TypeSuggestion] = None


class SchemaRecommender:
    """Coordinates feature extraction and type ranking for a page."""

    def __init__(
        self,
        selector: TypeSelector,
        assistant: Optional[SchemaAssistant] = None,
        *,
        feature_extractor: FeatureExtractionStrategy | None = None,
        candidate_generator: CandidateGenerationStrategy | None = None,
        policies: List[CandidatePolicy] | None = None,
    ) -> None:
        self.assistant = assistant
        self.feature_extractor = feature_extractor or HtmlFeatureExtractionStrategy()
        self.candidate_generator = candidate_generator or EmbeddingCandidateGenerationStrategy(selector)
        self.policies = list(policies) if policies is not None else [
            UrlPathFilterPolicy(),
            PageTypeBoostPolicy(),
        ]

    def recommend(
        self,
        html: str,
        *,
        url: str | None = None,
        top_k: int = 12,
    ) -> SchemaRecommendation:
        features = self.feature_extractor.extract(html, url=url)
        existing_types = sorted(set(features.raw.get("jsonld_types", [])))

        candidate_objects = self.candidate_generator.generate(features, top_k=top_k)
        filtered_out: List[Dict[str, Any]] = []
        for policy in self.policies:
            result = policy.apply(candidate_objects, features=features, url=url)
            candidate_objects = result.candidates
            filtered_out.extend(result.rejected)

        ordered_candidates = [candidate.type for candidate in candidate_objects]
        llm_suggestion: Optional[TypeSuggestion] = None
        if self.assistant and self.assistant.active():
            llm_suggestion = self.assistant.suggest_types(features, candidate_objects, existing_types)
            if llm_suggestion:
                ordered_candidates = [llm_suggestion.primary] + llm_suggestion.alternatives

        primary, also = choose_types(candidate_objects, existing=existing_types)
        recommended_order = [primary] if primary else []
        recommended_order.extend(also)
        for name in ordered_candidates:
            if name and name not in recommended_order and name not in existing_types:
                recommended_order.append(name)

        recommended_types = [
            type_name
            for type_name in recommended_order
            if type_name and type_name not in existing_types
        ]
        primary_type = recommended_types[0] if recommended_types else None
        alternative_types = recommended_types[1:4]

        return SchemaRecommendation(
            features=features,
            candidates=candidate_objects,
            filtered_out=filtered_out,
            existing_types=existing_types,
            recommended_types=recommended_types,
            primary_type=primary_type,
            alternative_types=alternative_types,
            confidence=self._confidence_for_primary(primary_type, candidate_objects),
            llm_suggestion=llm_suggestion,
        )

    @staticmethod
    def _confidence_for_primary(primary: Optional[str], candidates: List[TypeCandidate]) -> float:
        if not primary:
            return 0.0
        for candidate in candidates:
            if candidate.type == primary:
                return candidate.score
        return 0.0
