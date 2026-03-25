from schema_suggester.core.schema_filter import filter_candidates
from schema_suggester.core.typer import TypeCandidate


def make_candidate(name: str, score: float = 1.0) -> TypeCandidate:
    return TypeCandidate(type=name, score=score, embedding_score=score, rerank_score=0.0, why=[])


def test_product_allowed_on_product_path() -> None:
    candidates = [make_candidate("Product"), make_candidate("Offer"), make_candidate("Article", 0.8)]
    result = filter_candidates(candidates, "https://example.com/products/widget-2000")
    names = [cand.type for cand in result.accepted]
    assert "Product" in names
    assert "Offer" in names
    assert not any(item["type"] == "Product" for item in result.rejected)


def test_product_filtered_on_non_product_path() -> None:
    candidates = [make_candidate("Product"), make_candidate("BlogPosting", 0.9)]
    result = filter_candidates(candidates, "https://example.com/blog/widget-2000")
    names = [cand.type for cand in result.accepted]
    assert "BlogPosting" in names
    assert "Product" not in names
    assert any(item["type"] == "Product" for item in result.rejected)
