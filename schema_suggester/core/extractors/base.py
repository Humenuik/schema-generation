"""Base protocol and runner for feature extractors."""
from __future__ import annotations

import logging
from typing import List, Protocol

from bs4 import BeautifulSoup

from schema_suggester.core.html_features import FeatureSet

LOGGER = logging.getLogger(__name__)


class Extractor(Protocol):
    """Protocol for domain-specific feature extractors.

    Extractors augment a FeatureSet in-place with signals and values
    discovered from the parsed HTML tree.
    """

    def extract(self, soup: BeautifulSoup, features: FeatureSet) -> None:
        """Augment *features* using *soup*. Must not raise."""
        ...


def run_extractors(extractors: List[Extractor], soup: BeautifulSoup, features: FeatureSet) -> None:
    """Run each extractor, catching and logging any exceptions."""
    for extractor in extractors:
        try:
            extractor.extract(soup, features)
        except Exception as exc:  # pragma: no cover
            LOGGER.debug("Extractor %s failed: %s", type(extractor).__name__, exc)
