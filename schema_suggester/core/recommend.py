"""Property recommendation utilities."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Set

from schema_suggester.core.html_features import FeatureSet
from schema_suggester.core.schema_graph import SchemaGraph

CORE_PROPERTIES = ["name", "description", "url", "image"]


@dataclass
class Recommendation:
    recommended: List[str]
    present: Dict[str, object]
    missing: List[str]


def compute(
    primary: str,
    also: List[str],
    graph: SchemaGraph,
    features: FeatureSet,
    limit: int = 25,
) -> Recommendation:
    seen: Set[str] = set()
    ordered: List[str] = []

    def _extend(properties: List[str]) -> None:
        for prop in properties:
            prop_lower = prop.strip()
            if not prop_lower:
                continue
            if prop_lower in seen:
                continue
            seen.add(prop_lower)
            ordered.append(prop_lower)

    _extend(CORE_PROPERTIES)
    _extend(graph.inherited_properties(primary))
    for alt in also:
        _extend(graph.inherited_properties(alt))

    property_values = _build_property_values(features)
    present = {key: property_values[key] for key in ordered if key in property_values}
    missing = [prop for prop in ordered if prop not in present][:limit]
    recommended = ordered[:limit]
    return Recommendation(recommended=recommended, present=present, missing=missing)


def _build_property_values(features: FeatureSet) -> Dict[str, object]:
    values: Dict[str, object] = {}
    if features.title:
        values["name"] = features.title
    if features.description:
        values["description"] = features.description
    og = features.raw.get("open_graph", {})
    if features.url:
        values["url"] = features.url
    elif og.get("url"):
        values["url"] = og["url"]
    image = og.get("image") or features.raw.get("twitter", {}).get("image")
    if image:
        values["image"] = [image]
    if "price" in features.values and "currency" in features.values:
        values["offers"] = {
            "@type": "Offer",
            "price": features.values["price"],
            "priceCurrency": features.values["currency"],
        }
    if "ratingValue" in features.values:
        values["aggregateRating"] = {
            "@type": "AggregateRating",
            "ratingValue": features.values["ratingValue"],
        }
    if "author" in features.values:
        values["author"] = {
            "@type": "Person",
            "name": features.values["author"],
        }
    if "datePublished" in features.values:
        values["datePublished"] = features.values["datePublished"]
    if "startDate" in features.values:
        values["startDate"] = features.values["startDate"]
    if "endDate" in features.values:
        values["endDate"] = features.values["endDate"]
    return values
