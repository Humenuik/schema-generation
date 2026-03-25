from schema_suggester.core.embedding import EmbeddingModel, SimpleReranker, TypeEmbeddingIndex, TypeSelector
from schema_suggester.core.schema_graph import SchemaType
from schema_suggester.core.typer import TypeCandidate, choose_types, score_candidates
from schema_suggester.core.html_features import FeatureSet


class DummyGraph:
    def __init__(self) -> None:
        self.types = {
            "Product": SchemaType(
                name="Product",
                description="A product for sale",
                properties={"price", "brand"},
            ),
            "Offer": SchemaType(
                name="Offer",
                description="An offer to sell something",
                properties={"price", "availability"},
            ),
            "Article": SchemaType(
                name="Article",
                description="Written creative work",
                properties={"headline", "author"},
            ),
        }


def make_features() -> FeatureSet:
    return FeatureSet(
        title="Widget 3000",
        description="A product widget",
        text="This product is ready for sale with great price",
        tokens=["widget", "product", "sale", "price"],
        url=None,
        signals=["price detected", "call-to-action"],
        flags={},
        values={},
        raw={"jsonld_types": []},
    )


def test_type_selector_prioritises_product() -> None:
    graph = DummyGraph()
    embedder = EmbeddingModel()
    index = TypeEmbeddingIndex(graph, embedder)
    selector = TypeSelector(index, SimpleReranker(weight=0.0))
    features = make_features()
    candidates = score_candidates(features, selector, top_k=3)
    assert candidates
    assert candidates[0].type == "Product"


def test_choose_types_skips_existing() -> None:
    candidates = [
        TypeCandidate(type="Product", score=0.9, embedding_score=0.9, rerank_score=0.1, why=[]),
        TypeCandidate(type="Offer", score=0.8, embedding_score=0.8, rerank_score=0.1, why=[]),
    ]
    primary, alternatives = choose_types(candidates, existing={"Product"})
    assert primary == "Offer"
    assert alternatives == []
