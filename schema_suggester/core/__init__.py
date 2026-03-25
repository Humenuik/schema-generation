"""Core utilities exports."""
from schema_suggester.core.schema_graph import SchemaGraph, SchemaGraphError
from schema_suggester.core.html_features import FeatureSet, extract
from schema_suggester.core.typer import TypeCandidate, choose_types, score_candidates
from schema_suggester.core.embedding import EmbeddingModel, TypeEmbeddingIndex, SimpleReranker, TypeSelector
from schema_suggester.core.recommend import Recommendation, compute
from schema_suggester.core.render import compose
from schema_suggester.core.schema_recommender import SchemaRecommendation, SchemaRecommender
from schema_suggester.core.recommender_strategies import (
    CandidateGenerationStrategy,
    CandidatePolicy,
    CandidatePolicyResult,
    EmbeddingCandidateGenerationStrategy,
    FeatureExtractionStrategy,
    HtmlFeatureExtractionStrategy,
    PageTypeBoostPolicy,
    UrlPathFilterPolicy,
)
from schema_suggester.core.site_scan import PageScore, SiteScanConfig, scan_site_with_recommender
from schema_suggester.core.validation import ValidationError, validate_html, validate_jsonld, validate_url

__all__ = [
    "SchemaGraph",
    "SchemaGraphError",
    "FeatureSet",
    "EmbeddingModel",
    "TypeEmbeddingIndex",
    "TypeSelector",
    "SimpleReranker",
    "TypeCandidate",
    "Recommendation",
    "extract",
    "score_candidates",
    "choose_types",
    "compute",
    "compose",
    "SchemaRecommendation",
    "SchemaRecommender",
    "CandidatePolicyResult",
    "FeatureExtractionStrategy",
    "CandidateGenerationStrategy",
    "CandidatePolicy",
    "HtmlFeatureExtractionStrategy",
    "EmbeddingCandidateGenerationStrategy",
    "UrlPathFilterPolicy",
    "PageTypeBoostPolicy",
    "SiteScanConfig",
    "PageScore",
    "scan_site_with_recommender",
    "ValidationError",
    "validate_url",
    "validate_html",
    "validate_jsonld",
]
