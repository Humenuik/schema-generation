import pytest

from schema_suggester.core.embedding import RankedCandidate
from schema_suggester.core.recommender_strategies import CandidatePolicyResult, PageTypeBoostPolicy
from schema_suggester.core.schema_recommender import SchemaRecommender
from schema_suggester.core.typer import TypeCandidate


class FakeSelector:
    def __init__(self, ranked: list[RankedCandidate]) -> None:
        self._ranked = ranked

    def select(self, _features: object, top_k: int = 10) -> list[RankedCandidate]:
        return self._ranked[:top_k]


def _candidate(name: str, score: float) -> RankedCandidate:
    return RankedCandidate(
        name=name,
        embedding_score=score,
        rerank_score=score,
        final_score=score,
        why=[f"score {score}"],
    )


class ForceArticlePolicy:
    def apply(
        self,
        candidates: list[TypeCandidate],
        *,
        features: object,
        url: str | None,
    ) -> CandidatePolicyResult:
        del features, url
        article = [candidate for candidate in candidates if candidate.type == "Article"]
        others = [candidate for candidate in candidates if candidate.type != "Article"]
        return CandidatePolicyResult(candidates=article + others, rejected=[])


def test_recommender_filters_candidates_by_url_path() -> None:
    selector = FakeSelector([_candidate("Product", 0.95), _candidate("Article", 0.80)])
    recommender = SchemaRecommender(selector)
    html = "<html><head><title>Widget</title></head><body><button>Add to Cart</button></body></html>"

    result = recommender.recommend(html, url="https://example.com/products/widget-2000", top_k=5)

    assert result.primary_type == "Product"
    assert [candidate.type for candidate in result.candidates] == ["Product"]
    assert any(item["type"] == "Article" for item in result.filtered_out)


def test_recommender_skips_existing_jsonld_types() -> None:
    selector = FakeSelector([_candidate("Product", 0.95), _candidate("Offer", 0.70)])
    recommender = SchemaRecommender(selector)
    html = """
    <html>
      <head><title>Widget</title></head>
      <body>
        <script type="application/ld+json">
          {"@context": "https://schema.org", "@type": "Product"}
        </script>
      </body>
    </html>
    """

    result = recommender.recommend(html, url="https://example.com/products/widget-2000")

    assert result.existing_types == ["Product"]
    assert result.primary_type == "Offer"
    assert result.alternative_types == []
    assert result.recommended_types == ["Offer"]
    assert result.confidence == pytest.approx(0.70)


def test_recommender_page_type_boosts_product_signals() -> None:
    selector = FakeSelector([_candidate("Article", 0.91), _candidate("Product", 0.75)])
    recommender = SchemaRecommender(selector, policies=[PageTypeBoostPolicy()])
    html = """
    <html>
      <head><title>Widget</title></head>
      <body>
        <div class="price">$49.99</div>
        <button>Add to Cart</button>
      </body>
    </html>
    """

    result = recommender.recommend(html, url="https://example.com/products/widget-2000")

    assert result.primary_type == "Product"
    assert result.confidence == pytest.approx(0.75)
    assert any("page-type policy boost" in signal for signal in result.candidates[0].why)


def test_recommender_accepts_custom_policy_pipeline() -> None:
    selector = FakeSelector([_candidate("Product", 0.95), _candidate("Article", 0.80)])
    recommender = SchemaRecommender(selector, policies=[ForceArticlePolicy()])
    html = "<html><head><title>Story</title></head><body><p>By Jane Doe</p></body></html>"

    result = recommender.recommend(html, url="https://example.com/anything")

    assert result.primary_type == "Article"
