"""Output quality validation tests.

These tests verify that the full recommendation pipeline produces correct type
suggestions for well-known page patterns using the HTML fixtures. They use a
controlled FakeSelector to isolate the signal-detection and policy layers from
the embedding model (which requires a downloaded model at runtime).

The key insight: even with perfect embedding scores going in, the
PageTypeBoostPolicy and UrlPathFilterPolicy must correctly rank or filter
candidates based on the signals detected from the fixture HTML. This validates
signal detection → policy → type selection quality without requiring a live model.
"""
from __future__ import annotations

from pathlib import Path

from schema_suggester.core.embedding import RankedCandidate
from schema_suggester.core.recommender_strategies import PageTypeBoostPolicy, UrlPathFilterPolicy
from schema_suggester.core.schema_recommender import SchemaRecommender

FIXTURES = Path(__file__).parent / "fixtures"


def _load(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class FakeSelector:
    """Returns a fixed ranked list regardless of features."""

    def __init__(self, *names: str, base_score: float = 0.70) -> None:
        self._ranked = [
            RankedCandidate(
                name=name,
                embedding_score=base_score - i * 0.05,
                rerank_score=base_score - i * 0.05,
                final_score=base_score - i * 0.05,
                why=[f"rank {i}"],
            )
            for i, name in enumerate(names)
        ]

    def select(self, _features: object, top_k: int = 10) -> list[RankedCandidate]:
        return self._ranked[:top_k]


# ---------------------------------------------------------------------------
# Product page
# ---------------------------------------------------------------------------

class TestProductQuality:
    """Product signals (price, add-to-cart, rating) should make Product rank first."""

    def test_product_boosted_over_article(self) -> None:
        html = _load("product.html")
        # Article ranks above Product in raw embeddings
        selector = FakeSelector("Article", "Product", "Event", "Recipe")
        recommender = SchemaRecommender(
            selector,
            policies=[PageTypeBoostPolicy(), UrlPathFilterPolicy()],
        )
        result = recommender.recommend(html, url="https://store.acme.com/products/widget-2000")
        # Product must win after boost
        assert result.primary_type == "Product", (
            f"Expected Product, got {result.primary_type}. "
            f"Signals: {result.features.signals}"
        )

    def test_product_signals_present(self) -> None:
        html = _load("product.html")
        selector = FakeSelector("Product", "Article")
        recommender = SchemaRecommender(selector, policies=[PageTypeBoostPolicy()])
        result = recommender.recommend(html)
        signals = result.features.signals
        assert any("price" in s for s in signals), "Price signal missing"
        assert any("cart" in s.lower() for s in signals), "Add-to-cart signal missing"
        assert any("rating" in s for s in signals), "Rating signal missing"


# ---------------------------------------------------------------------------
# Article / blog post
# ---------------------------------------------------------------------------

class TestArticleQuality:
    """Article signals (author, publish date, long text) should keep Article ranked."""

    def test_article_not_filtered_on_blog_url(self) -> None:
        html = _load("article.html")
        selector = FakeSelector("Article", "BlogPosting", "Product")
        recommender = SchemaRecommender(
            selector,
            policies=[UrlPathFilterPolicy(), PageTypeBoostPolicy()],
        )
        result = recommender.recommend(html, url="https://example.com/blog/renewable-energy")
        # Article should remain (blog path is compatible)
        assert result.primary_type in ("Article", "BlogPosting"), (
            f"Expected Article/BlogPosting, got {result.primary_type}"
        )

    def test_article_signals_present(self) -> None:
        html = _load("article.html")
        selector = FakeSelector("Article")
        recommender = SchemaRecommender(selector, policies=[PageTypeBoostPolicy()])
        result = recommender.recommend(html)
        signals = result.features.signals
        assert any("author" in s for s in signals), "Author signal missing"
        assert any("date" in s for s in signals), "Publish date signal missing"


# ---------------------------------------------------------------------------
# Event page
# ---------------------------------------------------------------------------

class TestEventQuality:
    """Event signals (start date, address) should keep Event ranked."""

    def test_event_signals_present(self) -> None:
        html = _load("event.html")
        selector = FakeSelector("Event", "Product", "Article")
        recommender = SchemaRecommender(selector, policies=[PageTypeBoostPolicy()])
        result = recommender.recommend(html, url="https://example.com/events/pycon-2025")
        signals = result.features.signals
        assert any("event" in s.lower() for s in signals), "Event schedule signal missing"
        assert any("address" in s.lower() for s in signals), "Address signal missing"

    def test_event_not_filtered_on_events_url(self) -> None:
        html = _load("event.html")
        selector = FakeSelector("Event", "Product")
        recommender = SchemaRecommender(
            selector,
            policies=[UrlPathFilterPolicy(), PageTypeBoostPolicy()],
        )
        result = recommender.recommend(html, url="https://example.com/events/pycon-2025")
        assert result.primary_type == "Event", f"Expected Event, got {result.primary_type}"


# ---------------------------------------------------------------------------
# FAQ page
# ---------------------------------------------------------------------------

class TestFaqQuality:
    """FAQ pages should have FAQ signal detected."""

    def test_faq_signal_present(self) -> None:
        html = _load("faq.html")
        selector = FakeSelector("FAQPage", "Article", "Product")
        recommender = SchemaRecommender(selector, policies=[PageTypeBoostPolicy()])
        result = recommender.recommend(html, url="https://example.com/faq")
        signals = result.features.signals
        assert any("faq" in s.lower() for s in signals), f"FAQ signal missing. Signals: {signals}"

    def test_faq_primary_type(self) -> None:
        html = _load("faq.html")
        selector = FakeSelector("FAQPage", "Article")
        recommender = SchemaRecommender(selector, policies=[PageTypeBoostPolicy()])
        result = recommender.recommend(html)
        assert result.primary_type == "FAQPage"


# ---------------------------------------------------------------------------
# Existing structured data is respected
# ---------------------------------------------------------------------------

class TestExistingSchemaRespected:
    def test_existing_type_excluded_from_recommendations(self) -> None:
        """If Product is already in JSON-LD, recommender should not suggest it again."""
        html = _load("product.html")
        # Inject existing JSON-LD into the HTML
        injected = html.replace(
            "</head>",
            '<script type="application/ld+json">{"@context":"https://schema.org","@type":"Product"}</script></head>',
        )
        selector = FakeSelector("Product", "Offer", "IndividualProduct")
        recommender = SchemaRecommender(selector, policies=[])
        result = recommender.recommend(injected, url="https://store.acme.com/products/widget-2000")
        assert result.existing_types == ["Product"]
        assert "Product" not in result.recommended_types
        assert result.primary_type != "Product"
