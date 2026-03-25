"""Article/blog-post feature extractor."""
from __future__ import annotations

import re

from bs4 import BeautifulSoup

from schema_suggester.core.html_features import FeatureSet

_WORD_COUNT_THRESHOLD = 400
_SECTION_RE = re.compile(r"\b(introduction|conclusion|summary|abstract)\b", re.I)


class ArticleExtractor:
    """Augments FeatureSet with article-specific signals: word count, sections, modified date."""

    def extract(self, soup: BeautifulSoup, features: FeatureSet) -> None:
        self._extract_word_count(features)
        self._extract_modified_date(soup, features)
        self._extract_keywords(soup, features)
        self._extract_section_signals(features)
        self._extract_publisher(soup, features)

    # ------------------------------------------------------------------

    def _extract_word_count(self, features: FeatureSet) -> None:
        count = len(features.text.split())
        features.values["wordCount"] = count
        if count >= _WORD_COUNT_THRESHOLD:
            features.flags["has_article_body"] = True

    def _extract_modified_date(self, soup: BeautifulSoup, features: FeatureSet) -> None:
        if "dateModified" in features.values:
            return
        node = (
            soup.find(attrs={"itemprop": "dateModified"})
            or soup.find("meta", attrs={"property": "article:modified_time"})
            or soup.find("meta", attrs={"name": "last-modified"})
        )
        if node:
            value = node.get("content") or node.get_text(strip=True)
            if value:
                features.values["dateModified"] = value
                features.signals.append(f"modified date detected: {value}")

    def _extract_keywords(self, soup: BeautifulSoup, features: FeatureSet) -> None:
        meta = soup.find("meta", attrs={"name": "keywords"})
        if meta and meta.get("content"):
            features.values["keywords"] = meta["content"].strip()

    def _extract_section_signals(self, features: FeatureSet) -> None:
        if _SECTION_RE.search(features.text):
            features.signals.append("article sections detected (intro/conclusion/summary)")

    def _extract_publisher(self, soup: BeautifulSoup, features: FeatureSet) -> None:
        if "publisher" in features.values:
            return
        node = soup.find(attrs={"itemprop": "publisher"})
        if node:
            name_node = node.find(attrs={"itemprop": "name"})
            value = (name_node or node).get_text(strip=True)
            if value:
                features.values["publisher"] = value
                features.signals.append(f"publisher detected: {value}")
                return
        # og:site_name is a reliable publisher proxy
        site_name = features.raw.get("open_graph", {}).get("site_name")
        if site_name:
            features.values["publisher"] = site_name
