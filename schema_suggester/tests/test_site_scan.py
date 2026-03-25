from dataclasses import dataclass

from schema_suggester.core.html_features import FeatureSet
from schema_suggester.core.site_scan import SiteScanConfig, scan_site


@dataclass
class FakeRecommendation:
    features: FeatureSet
    candidates: list[object]
    filtered_out: list[dict[str, object]]
    existing_types: list[str]
    recommended_types: list[str]
    primary_type: str | None
    alternative_types: list[str]
    confidence: float
    llm_suggestion: object | None = None


class FakeRecommender:
    def __init__(self) -> None:
        self.urls: list[str] = []

    def recommend(self, html: str, *, url: str | None = None, top_k: int = 12) -> FakeRecommendation:
        del html, top_k
        self.urls.append(url or "")
        return FakeRecommendation(
            features=FeatureSet(
                title="Page",
                description=None,
                text="",
                tokens=[],
                url=url,
                signals=["test signal"],
                flags={},
                values={},
                raw={},
            ),
            candidates=[],
            filtered_out=[],
            existing_types=[],
            recommended_types=["WebPage"],
            primary_type="WebPage",
            alternative_types=[],
            confidence=0.75,
        )


class FakeFetcher:
    def __init__(self, pages: dict[str, str], failing: set[str] | None = None) -> None:
        self.pages = pages
        self.failing = failing or set()

    def fetch(self, url: str) -> tuple[str, str]:
        if url in self.failing:
            raise RuntimeError("boom")
        return url, self.pages[url]


def test_scan_site_crawls_same_host_links_only() -> None:
    pages = {
        "https://example.com/": """
            <html><body>
              <a href="/about">About</a>
              <a href="https://example.com/products">Products</a>
              <a href="https://external.com/">External</a>
              <a href="mailto:test@example.com">Mail</a>
            </body></html>
        """,
        "https://example.com/about": "<html><body><a href='/products'>Products</a></body></html>",
        "https://example.com/products": "<html><body>Products</body></html>",
    }
    recommender = FakeRecommender()
    fetcher = FakeFetcher(pages)
    config = SiteScanConfig(start_url="https://example.com/", max_pages=10, max_depth=2)

    results = scan_site(recommender, config, fetcher=fetcher)

    crawled_urls = [row.url for row in results]
    assert len(results) == 3
    assert "https://example.com" not in crawled_urls
    assert "https://example.com/" in crawled_urls
    assert "https://example.com/about" in crawled_urls
    assert "https://example.com/products" in crawled_urls
    assert all(url.startswith("https://example.com") for url in recommender.urls)


def test_scan_site_records_fetch_errors() -> None:
    pages = {
        "https://example.com/": "<html><body><a href='/missing'>Missing</a></body></html>",
        "https://example.com/missing": "<html><body>Missing</body></html>",
    }
    recommender = FakeRecommender()
    fetcher = FakeFetcher(pages, failing={"https://example.com/missing"})
    config = SiteScanConfig(start_url="https://example.com/", max_pages=5, max_depth=2)

    results = scan_site(recommender, config, fetcher=fetcher)

    assert len(results) == 2
    assert any(row.status == "fetch_error" for row in results)
    assert any(row.status == "scored" for row in results)
