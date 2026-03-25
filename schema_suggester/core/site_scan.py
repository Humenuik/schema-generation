"""Site crawling and schema scoring workflow."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import re
from typing import List, Optional, Protocol, Set, Tuple
from urllib.parse import urljoin, urlparse, urlunparse
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup

from schema_suggester.core.schema_recommender import SchemaRecommendation, SchemaRecommender


@dataclass(frozen=True)
class SiteScanConfig:
    """Configuration for crawling and scoring a website."""

    start_url: str
    max_pages: int = 25
    max_depth: int = 2
    top_k: int = 12
    include_subdomains: bool = False
    request_timeout: float = 20.0
    user_agent: str = "schema-suggester/1.0"
    keep_query_string: bool = False


@dataclass
class PageScore:
    """Schema scoring summary for a single crawled page."""

    url: str
    depth: int
    status: str
    error: Optional[str]
    primary_type: Optional[str]
    confidence: float
    recommended_types: List[str]
    alternative_types: List[str]
    existing_types: List[str]
    signals: List[str]


class PageFetcher(Protocol):
    """Protocol for fetching raw HTML pages."""

    def fetch(self, url: str) -> Tuple[str, str]:
        """Return resolved URL and HTML body for the requested URL."""


class Recommender(Protocol):
    """Protocol for schema recommendation engines."""

    def recommend(self, html: str, *, url: str | None = None, top_k: int = 12) -> SchemaRecommendation:
        """Recommend schema types for one HTML page."""


class HttpPageFetcher:
    """HTTP implementation for fetching page HTML."""

    def __init__(self, *, timeout: float = 20.0, user_agent: str = "schema-suggester/1.0") -> None:
        self.timeout = timeout
        self.user_agent = user_agent

    def fetch(self, url: str) -> Tuple[str, str]:
        request = Request(url, headers={"User-Agent": self.user_agent})
        with urlopen(request, timeout=self.timeout) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            html = response.read().decode(charset, errors="ignore")
            resolved = response.geturl() or url
            return resolved, html


def scan_site(
    recommender: Recommender,
    config: SiteScanConfig,
    *,
    fetcher: Optional[PageFetcher] = None,
) -> List[PageScore]:
    """Crawl a site from a start URL and score each page."""
    start_url = normalize_url(config.start_url, keep_query_string=config.keep_query_string)
    if not start_url:
        raise ValueError(f"Unsupported start URL: {config.start_url}")

    parsed_start = urlparse(start_url)
    start_host = parsed_start.hostname or ""
    active_fetcher = fetcher or HttpPageFetcher(
        timeout=config.request_timeout,
        user_agent=config.user_agent,
    )

    queue: deque[Tuple[str, int]] = deque([(start_url, 0)])
    visited: Set[str] = set()
    enqueued: Set[str] = {start_url}
    results: List[PageScore] = []

    while queue and len(results) < config.max_pages:
        current_url, depth = queue.popleft()
        if current_url in visited:
            continue
        visited.add(current_url)

        try:
            resolved_url, html = active_fetcher.fetch(current_url)
            canonical_url = (
                normalize_url(resolved_url, keep_query_string=config.keep_query_string)
                or current_url
            )
            recommendation = recommender.recommend(html, url=canonical_url, top_k=config.top_k)
            results.append(
                PageScore(
                    url=canonical_url,
                    depth=depth,
                    status="scored",
                    error=None,
                    primary_type=recommendation.primary_type,
                    confidence=recommendation.confidence,
                    recommended_types=recommendation.recommended_types,
                    alternative_types=recommendation.alternative_types,
                    existing_types=recommendation.existing_types,
                    signals=recommendation.features.signals,
                )
            )
            if depth >= config.max_depth:
                continue
            links = extract_links(
                html,
                base_url=canonical_url,
                start_host=start_host,
                include_subdomains=config.include_subdomains,
                keep_query_string=config.keep_query_string,
            )
            for link in links:
                if link in visited or link in enqueued:
                    continue
                queue.append((link, depth + 1))
                enqueued.add(link)
        except Exception as exc:
            results.append(
                PageScore(
                    url=current_url,
                    depth=depth,
                    status="fetch_error",
                    error=str(exc),
                    primary_type=None,
                    confidence=0.0,
                    recommended_types=[],
                    alternative_types=[],
                    existing_types=[],
                    signals=[],
                )
            )
    return results


def extract_links(
    html: str,
    *,
    base_url: str,
    start_host: str,
    include_subdomains: bool,
    keep_query_string: bool,
) -> List[str]:
    """Extract in-scope absolute links from HTML."""
    soup = BeautifulSoup(html, "lxml")
    links: Set[str] = set()
    for anchor in soup.find_all("a", href=True):
        href = (anchor.get("href") or "").strip()
        if not href or href.startswith("#"):
            continue
        if href.lower().startswith(("mailto:", "tel:", "javascript:")):
            continue
        absolute = urljoin(base_url, href)
        normalized = normalize_url(absolute, keep_query_string=keep_query_string)
        if not normalized:
            continue
        if not _is_in_scope(normalized, start_host=start_host, include_subdomains=include_subdomains):
            continue
        links.add(normalized)
    return sorted(links)


def normalize_url(url: str, *, keep_query_string: bool) -> Optional[str]:
    """Normalize URLs for queue deduplication."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return None
    if not parsed.netloc:
        return None
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    query = parsed.query if keep_query_string else ""
    return urlunparse((scheme, netloc, path, "", query, ""))


def _is_in_scope(url: str, *, start_host: str, include_subdomains: bool) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    root = start_host.lower()
    if not host or not root:
        return False
    if host == root:
        return True
    if include_subdomains:
        return host.endswith(f".{root}")
    return False


def scan_site_with_recommender(
    recommender: SchemaRecommender,
    config: SiteScanConfig,
) -> List[PageScore]:
    """Convenience wrapper preserving explicit SchemaRecommender typing."""
    return scan_site(recommender, config)
