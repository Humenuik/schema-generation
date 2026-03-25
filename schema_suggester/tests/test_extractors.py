"""Tests for domain-specific feature extractors."""
from __future__ import annotations

from pathlib import Path

from bs4 import BeautifulSoup

from schema_suggester.core.html_features import extract
from schema_suggester.core.extractors import ProductExtractor, ArticleExtractor, run_extractors

FIXTURES = Path(__file__).parent / "fixtures"


def _load_fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# ProductExtractor
# ---------------------------------------------------------------------------

class TestProductExtractor:
    def test_extracts_brand(self) -> None:
        html = _load_fixture("product.html")
        features = extract(html, url="https://store.acme.com/products/widget-2000")
        soup = BeautifulSoup(html, "lxml")
        ProductExtractor().extract(soup, features)
        assert features.values.get("brand") == "Acme Corporation"

    def test_extracts_sku(self) -> None:
        html = _load_fixture("product.html")
        features = extract(html)
        soup = BeautifulSoup(html, "lxml")
        ProductExtractor().extract(soup, features)
        assert features.values.get("sku") == "WGT-2000-BLK"

    def test_extracts_availability_instock(self) -> None:
        html = _load_fixture("product.html")
        features = extract(html)
        soup = BeautifulSoup(html, "lxml")
        ProductExtractor().extract(soup, features)
        assert features.flags.get("has_availability")
        assert "InStock" in features.values.get("availability", "")

    def test_currency_normalised(self) -> None:
        html = _load_fixture("product.html")
        features = extract(html)
        soup = BeautifulSoup(html, "lxml")
        ProductExtractor().extract(soup, features)
        # Currency symbol from html_features, normalised to ISO code by ProductExtractor
        assert features.values.get("priceCurrency") == "USD"

    def test_availability_from_text(self) -> None:
        html = "<html><body><p>Out of stock – check back soon.</p></body></html>"
        features = extract(html)
        soup = BeautifulSoup(html, "lxml")
        ProductExtractor().extract(soup, features)
        assert "OutOfStock" in features.values.get("availability", "")


# ---------------------------------------------------------------------------
# ArticleExtractor
# ---------------------------------------------------------------------------

class TestArticleExtractor:
    def test_extracts_modified_date(self) -> None:
        html = _load_fixture("article.html")
        features = extract(html)
        soup = BeautifulSoup(html, "lxml")
        ArticleExtractor().extract(soup, features)
        assert features.values.get("dateModified") == "2024-06-20T11:30:00Z"

    def test_extracts_keywords(self) -> None:
        html = _load_fixture("article.html")
        features = extract(html)
        soup = BeautifulSoup(html, "lxml")
        ArticleExtractor().extract(soup, features)
        assert "renewable" in features.values.get("keywords", "")

    def test_extracts_publisher_from_og(self) -> None:
        html = _load_fixture("article.html")
        features = extract(html)
        soup = BeautifulSoup(html, "lxml")
        ArticleExtractor().extract(soup, features)
        assert features.values.get("publisher") == "Tech Blog"

    def test_word_count_sets_article_flag(self) -> None:
        html = _load_fixture("article.html")
        features = extract(html)
        soup = BeautifulSoup(html, "lxml")
        ArticleExtractor().extract(soup, features)
        assert features.values.get("wordCount", 0) > 200
        assert features.flags.get("has_article_body")

    def test_section_signal(self) -> None:
        html = _load_fixture("article.html")
        features = extract(html)
        soup = BeautifulSoup(html, "lxml")
        ArticleExtractor().extract(soup, features)
        assert any("section" in s for s in features.signals)


# ---------------------------------------------------------------------------
# run_extractors helper
# ---------------------------------------------------------------------------

class TestRunExtractors:
    def test_runs_multiple_extractors(self) -> None:
        html = _load_fixture("product.html")
        features = extract(html)
        soup = BeautifulSoup(html, "lxml")
        run_extractors([ProductExtractor(), ArticleExtractor()], soup, features)
        # ProductExtractor should fire
        assert "brand" in features.values
        # ArticleExtractor should also fire
        assert "wordCount" in features.values

    def test_bad_extractor_does_not_raise(self) -> None:
        class BrokenExtractor:
            def extract(self, soup, features):  # type: ignore[override]
                raise RuntimeError("boom")

        html = "<html><body><p>hello</p></body></html>"
        features = extract(html)
        soup = BeautifulSoup(html, "lxml")
        # Should not raise despite broken extractor
        run_extractors([BrokenExtractor()], soup, features)  # type: ignore[list-item]


# ---------------------------------------------------------------------------
# Fixture-based integration: html_features + fixtures
# ---------------------------------------------------------------------------

class TestFixtures:
    def test_product_fixture_signals(self) -> None:
        html = _load_fixture("product.html")
        features = extract(html)
        assert features.title == "Widget 2000 – Acme Store"
        assert features.flags.get("has_price")
        assert features.flags.get("has_rating")
        assert features.flags.get("has_add_to_cart")

    def test_article_fixture_signals(self) -> None:
        html = _load_fixture("article.html")
        features = extract(html)
        assert features.flags.get("has_author")
        assert features.flags.get("has_date_published")
        assert features.flags.get("has_article_body")

    def test_event_fixture_signals(self) -> None:
        html = _load_fixture("event.html")
        features = extract(html)
        assert features.flags.get("has_event_date")
        assert features.flags.get("has_address")

    def test_faq_fixture_signals(self) -> None:
        html = _load_fixture("faq.html")
        features = extract(html)
        assert features.flags.get("has_faq")
