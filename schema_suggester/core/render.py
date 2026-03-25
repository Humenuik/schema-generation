"""JSON-LD rendering utilities."""
from __future__ import annotations

from typing import Dict, List

from schema_suggester.core.html_features import FeatureSet
from schema_suggester.core.recommend import Recommendation


def compose(
    primary: str,
    also: List[str],
    recommendation: Recommendation,
    features: FeatureSet,
) -> Dict[str, object]:
    jsonld: Dict[str, object] = {
        "@context": "https://schema.org",
        "@type": _compose_types(primary, also),
    }

    for prop, value in recommendation.present.items():
        if value == []:
            continue
        jsonld[prop] = value

    if features.flags.get("has_video"):
        video_url = features.raw.get("open_graph", {}).get("video")
        if video_url:
            jsonld.setdefault("video", {"@type": "VideoObject", "contentUrl": video_url})

    return jsonld


def _compose_types(primary: str, also: List[str]) -> object:
    if not also:
        return primary
    ordered = [primary] + [alt for alt in also if alt != primary]
    if len(ordered) == 1:
        return ordered[0]
    return ordered
