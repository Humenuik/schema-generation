"""URL-based schema filtering rules."""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, FrozenSet, Iterable, List, Sequence, Set, Tuple
from urllib.parse import urlparse

from schema_suggester.core.typer import TypeCandidate


@dataclass(frozen=True)
class FilterRule:
    pattern: re.Pattern[str]
    description: str
    allowed_types: FrozenSet[str]


PATTERN_RULES: Tuple[FilterRule, ...] = (
    FilterRule(
        pattern=re.compile(r"/collections?(/|$)", re.IGNORECASE),
        description="collection listing", 
        allowed_types=frozenset({"CollectionPage", "ItemList", "Collection", "CreativeWorkSeries"}),
    ),
    FilterRule(
        pattern=re.compile(r"/products?(/|$)", re.IGNORECASE),
        description="product detail",
        allowed_types=frozenset({"Product", "Offer", "AggregateOffer", "ProductModel", "ProductGroup"}),
    ),
    FilterRule(
        pattern=re.compile(r"/categories?(/|$)", re.IGNORECASE),
        description="category listing",
        allowed_types=frozenset({"CollectionPage", "ItemList"}),
    ),
    FilterRule(
        pattern=re.compile(r"/blog(/|$)|/posts?/", re.IGNORECASE),
        description="blog or article",
        allowed_types=frozenset({"BlogPosting", "Article", "NewsArticle"}),
    ),
    FilterRule(
        pattern=re.compile(r"/events?(/|$)", re.IGNORECASE),
        description="event listing",
        allowed_types=frozenset({"Event", "EventSeries", "MusicEvent", "Festival"}),
    ),
    FilterRule(
        pattern=re.compile(r"/faq(/|$)|/help(/|$)", re.IGNORECASE),
        description="faq/help",
        allowed_types=frozenset({"FAQPage", "QAPage"}),
    ),
    FilterRule(
        pattern=re.compile(r"/(contact|about)(/|$)", re.IGNORECASE),
        description="contact/about",
        allowed_types=frozenset({"ContactPage", "AboutPage", "Organization"}),
    ),
    FilterRule(
        pattern=re.compile(r"/locations?|/stores?", re.IGNORECASE),
        description="location pages",
        allowed_types=frozenset({"LocalBusiness", "Store", "Place"}),
    ),
    FilterRule(
        pattern=re.compile(r"/recipes?(/|$)", re.IGNORECASE),
        description="recipe detail",
        allowed_types=frozenset({"Recipe"}),
    ),
    FilterRule(
        pattern=re.compile(r"/cart|/checkout", re.IGNORECASE),
        description="checkout experience",
        allowed_types=frozenset({"AddAction", "AcceptAction", "AchieveAction", "ActivateAction", "AgreeAction", "AllocateAction", "AppendAction", "ApplyAction", "ArriveAction", "AskAction", "AssessAction", "AssignAction", "Offer", "Order"}),
    ),
)

# Precompute quick lookups
TYPE_RESTRICTIONS: Dict[str, Set[FilterRule]] = {}
for rule in PATTERN_RULES:
    for type_name in rule.allowed_types:
        TYPE_RESTRICTIONS.setdefault(type_name, set()).add(rule)


@dataclass
class FilterResult:
    accepted: List[TypeCandidate]
    rejected: List[Dict[str, str]]


def filter_candidates(
    candidates: Sequence[TypeCandidate],
    url: str | None,
) -> FilterResult:
    path = _normalize_path(url)
    allowed_types = _allowed_types_for_path(path)
    restricted_types = set(TYPE_RESTRICTIONS.keys())
    accepted: List[TypeCandidate] = []
    rejected: List[Dict[str, str]] = []

    for candidate in candidates:
        type_name = candidate.type
        if type_name not in restricted_types:
            accepted.append(candidate)
            continue
        if allowed_types and type_name in allowed_types:
            accepted.append(candidate)
            continue
        if not allowed_types and type_name not in restricted_types:
            accepted.append(candidate)
            continue
        if type_name in allowed_types:
            accepted.append(candidate)
            continue
        constraint_descriptions = sorted({rule.description for rule in TYPE_RESTRICTIONS.get(type_name, set())})
        rejected.append(
            {
                "type": type_name,
                "reason": f"Restricted to {', '.join(constraint_descriptions)} pages",
                "urlPath": path or "/",
            }
        )
    return FilterResult(accepted=accepted, rejected=rejected)


def _allowed_types_for_path(path: str) -> Set[str]:
    allowed: Set[str] = set()
    for rule in PATTERN_RULES:
        if rule.pattern.search(path):
            allowed.update(rule.allowed_types)
    return allowed


def _normalize_path(url: str | None) -> str:
    if not url:
        return ""
    try:
        parsed = urlparse(url)
    except ValueError:
        return url
    return parsed.path or ""
