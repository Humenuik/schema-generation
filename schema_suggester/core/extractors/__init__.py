"""Concrete extractors that augment FeatureSet values with domain-specific signals."""
from __future__ import annotations

from schema_suggester.core.extractors.base import Extractor, run_extractors
from schema_suggester.core.extractors.product import ProductExtractor
from schema_suggester.core.extractors.article import ArticleExtractor

__all__ = [
    "Extractor",
    "run_extractors",
    "ProductExtractor",
    "ArticleExtractor",
]
