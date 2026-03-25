"""Command line interface for schema suggester."""
from __future__ import annotations

import argparse
import csv
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.request import Request, urlopen

from schema_suggester import config
from schema_suggester.core import (
    EmbeddingModel,
    FeatureSet,
    PageScore,
    Recommendation,
    SchemaGraph,
    SchemaRecommender,
    SiteScanConfig,
    SimpleReranker,
    TypeCandidate,
    TypeEmbeddingIndex,
    TypeSelector,
    compose,
    compute,
    scan_site_with_recommender,
    validate_url,
    validate_html,
    validate_jsonld,
    ValidationError,
)
from schema_suggester.core.llm import SchemaAssistant

LOGGER = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SCHEMA_HTML = REPO_ROOT / "schema-all.html"
DEFAULT_SCHEMA_CACHE = DEFAULT_SCHEMA_HTML.with_suffix(".graph.json")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser("schema-suggester")

    default_schema = DEFAULT_SCHEMA_HTML if DEFAULT_SCHEMA_HTML.exists() else None
    parser.add_argument(
        "--schema-html",
        default=str(default_schema) if default_schema else None,
        help="Path to schema-all.html release summary (defaults to repository copy)",
    )

    default_cache = DEFAULT_SCHEMA_CACHE if default_schema else None
    parser.add_argument(
        "--schema-cache",
        default=str(default_cache) if default_cache else None,
        help="Optional path for schema graph cache (defaults beside schema HTML)",
    )
    parser.add_argument(
        "--config",
        help="Path to models configuration YAML",
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    parser.add_argument(
        "--use-llm",
        action="store_true",
        help="Enable LLM-assisted refinement even if disabled in config",
    )
    parser.add_argument(
        "--skip-llm",
        action="store_true",
        help="Disable LLM usage regardless of config",
    )
    parser.add_argument(
        "--out",
        default="-",
        help="Output file path or '-' for stdout",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    file_parser = subparsers.add_parser("file", help="Process a local HTML file")
    file_parser.add_argument("html_path", help="Path to the HTML file to analyse")
    file_parser.add_argument(
        "--base-url",
        help="Optional canonical URL for the HTML document",
    )

    url_parser = subparsers.add_parser("url", help="Fetch and process a remote URL")
    url_parser.add_argument("target_url", help="URL to fetch and analyse")
    url_parser.add_argument(
        "--user-agent",
        default="schema-suggester/1.0",
        help="HTTP user agent for URL fetch",
    )

    site_parser = subparsers.add_parser("site", help="Crawl a site and score each in-scope URL")
    site_parser.add_argument("start_url", help="Starting URL for crawl")
    site_parser.add_argument(
        "--max-pages",
        type=int,
        default=25,
        help="Maximum number of pages to crawl",
    )
    site_parser.add_argument(
        "--max-depth",
        type=int,
        default=2,
        help="Maximum crawl depth from start URL",
    )
    site_parser.add_argument(
        "--include-subdomains",
        action="store_true",
        help="Include subdomains of the start host in crawl scope",
    )
    site_parser.add_argument(
        "--request-timeout",
        type=float,
        default=20.0,
        help="HTTP request timeout in seconds",
    )
    site_parser.add_argument(
        "--user-agent",
        default="schema-suggester/1.0",
        help="HTTP user agent for crawl requests",
    )

    batch_parser = subparsers.add_parser(
        "batch",
        help="Process a list of URLs from a CSV file (must have a 'url' column)",
    )
    batch_parser.add_argument("csv_path", help="Path to CSV file with a 'url' column")
    batch_parser.add_argument(
        "--user-agent",
        default="schema-suggester/1.0",
        help="HTTP user agent for URL fetches",
    )
    batch_parser.add_argument(
        "--request-timeout",
        type=float,
        default=20.0,
        help="HTTP request timeout in seconds",
    )

    return parser


def main(argv: List[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if not args.schema_html:
        parser.error("--schema-html is required when no repository schema-all.html is present")

    logging.basicConfig(level=getattr(logging, args.log_level), format="%(levelname)s %(name)s: %(message)s")

    settings = config.load_settings(args.config)
    LOGGER.debug("Loaded settings from %s", settings.source)

    use_llm = settings.models.llm.enabled
    if args.use_llm:
        use_llm = True
    if args.skip_llm:
        use_llm = False

    assistant: Optional[SchemaAssistant] = None
    if use_llm:
        settings.models.llm.enabled = True
        assistant = SchemaAssistant.from_settings(settings.models.llm)
        if not assistant.active():
            LOGGER.warning("LLM client unavailable; continuing without LLM assistance")
            assistant = None

    schema_graph = SchemaGraph(args.schema_html, cache_path=args.schema_cache).load_or_build()

    embed_model_name = settings.models.embeddings.get("model_name") if isinstance(settings.models.embeddings, dict) else None
    embedder = EmbeddingModel(embed_model_name)
    type_index = TypeEmbeddingIndex(schema_graph, embedder)
    selector = TypeSelector(type_index, SimpleReranker())
    schema_recommender = SchemaRecommender(selector, assistant=assistant)

    if args.command == "site":
        site_config = SiteScanConfig(
            start_url=args.start_url,
            max_pages=max(1, args.max_pages),
            max_depth=max(0, args.max_depth),
            top_k=12,
            include_subdomains=args.include_subdomains,
            request_timeout=args.request_timeout,
            user_agent=args.user_agent,
        )
        site_results = scan_site_with_recommender(schema_recommender, site_config)
        payload = _build_site_output(
            results=site_results,
            settings=settings,
            site_config=site_config,
            assistant=assistant,
        )
        _write_output(payload, args.out)
        scored_count = len([result for result in site_results if result.status == "scored"])
        LOGGER.info("Scored %s/%s crawled pages", scored_count, len(site_results))
        return 0

    if args.command == "batch":
        payload = _run_batch(args, schema_recommender, settings)
        _write_output(payload, args.out)
        total = len(payload["results"])
        succeeded = sum(1 for r in payload["results"] if r.get("error") is None)
        LOGGER.info("Batch complete: %s/%s URLs succeeded", succeeded, total)
        return 0

    html, source_ref = _load_html(args)
    type_recommendation = schema_recommender.recommend(html, url=source_ref, top_k=12)

    if type_recommendation.primary_type:
        recommendation = compute(
            type_recommendation.primary_type,
            type_recommendation.alternative_types,
            schema_graph,
            type_recommendation.features,
        )
        if assistant and assistant.active() and "description" not in recommendation.present:
            generated = assistant.generate_description(type_recommendation.features)
            if generated:
                recommendation.present["description"] = generated
                if "description" in recommendation.missing:
                    recommendation.missing.remove("description")
        jsonld = compose(
            type_recommendation.primary_type,
            type_recommendation.alternative_types,
            recommendation,
            type_recommendation.features,
        )
    else:
        recommendation = Recommendation(recommended=[], present={}, missing=[])
        jsonld = {}

    payload = _build_output(
        primary=type_recommendation.primary_type,
        alternatives=type_recommendation.alternative_types,
        candidates=type_recommendation.candidates,
        features=type_recommendation.features,
        recommendation=recommendation,
        jsonld=jsonld,
        settings=settings,
        source_ref=source_ref,
        assistant=assistant,
        existing_types=type_recommendation.existing_types,
        recommended_types=type_recommendation.recommended_types,
        filtered_out=type_recommendation.filtered_out,
    )

    jsonld_warnings = validate_jsonld(jsonld)
    if jsonld_warnings:
        for warning in jsonld_warnings:
            LOGGER.warning("JSON-LD validation: %s", warning)
        payload["jsonldWarnings"] = jsonld_warnings

    _write_output(payload, args.out)
    if type_recommendation.primary_type:
        LOGGER.info("Primary type to add: %s", type_recommendation.primary_type)
    else:
        LOGGER.info("No new schema types suggested; existing schema appears sufficient")
    return 0


def _fetch_url(url: str, user_agent: str, timeout: float) -> str:
    request = Request(url, headers={"User-Agent": user_agent})
    import socket
    old_timeout = socket.getdefaulttimeout()
    socket.setdefaulttimeout(timeout)
    try:
        with urlopen(request) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            return response.read().decode(charset, errors="ignore")
    finally:
        socket.setdefaulttimeout(old_timeout)


def _run_batch(
    args: argparse.Namespace,
    schema_recommender: SchemaRecommender,
    settings: config.Settings,
) -> Dict[str, Any]:
    csv_path = Path(args.csv_path).expanduser().resolve()
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    rows: List[Dict[str, Any]] = []
    with csv_path.open(newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        if reader.fieldnames is None or "url" not in reader.fieldnames:
            raise ValueError("CSV must have a 'url' column header")
        input_rows = list(reader)

    for row in input_rows:
        url = row.get("url", "").strip()
        if not url:
            rows.append({**row, "error": "empty url", "primaryType": None, "confidence": 0.0})
            continue
        LOGGER.info("Batch: fetching %s", url)
        try:
            html = _fetch_url(url, args.user_agent, args.request_timeout)
            rec = schema_recommender.recommend(html, url=url, top_k=12)
            rows.append({
                **row,
                "primaryType": rec.primary_type,
                "recommendedSchemaTypes": rec.recommended_types,
                "alternatives": rec.alternative_types,
                "confidence": rec.confidence,
                "signals": rec.features.signals if rec.features else [],
                "error": None,
            })
        except Exception as exc:
            LOGGER.warning("Batch: failed %s – %s", url, exc)
            rows.append({**row, "error": str(exc), "primaryType": None, "confidence": 0.0})

    return {
        "mode": "batch",
        "csvPath": str(csv_path),
        "total": len(rows),
        "succeeded": sum(1 for r in rows if r.get("error") is None),
        "failed": sum(1 for r in rows if r.get("error") is not None),
        "results": rows,
        "modelsConfig": settings.raw,
    }


def _load_html(args: argparse.Namespace) -> Tuple[str, str | None]:
    if args.command == "file":
        html_path = Path(args.html_path).expanduser().resolve()
        if not html_path.exists():
            raise FileNotFoundError(f"HTML file not found: {html_path}")
        html = html_path.read_text(encoding="utf-8", errors="ignore")
        validate_html(html, source=str(html_path))
        source_ref = args.base_url or html_path.as_uri()
        return html, source_ref
    if args.command == "url":
        try:
            validate_url(args.target_url)
        except ValidationError as exc:
            raise ValueError(str(exc)) from exc
        request = Request(args.target_url, headers={"User-Agent": args.user_agent})
        with urlopen(request) as response:
            charset = response.headers.get_content_charset() or "utf-8"
            html = response.read().decode(charset, errors="ignore")
        validate_html(html, source=args.target_url)
        return html, args.target_url
    raise ValueError(f"Unknown command: {args.command}")


def _build_output(
    *,
    primary: Optional[str],
    alternatives: List[str],
    candidates: List[TypeCandidate],
    features: FeatureSet,
    recommendation: Recommendation,
    jsonld: Dict[str, Any],
    settings: config.Settings,
    source_ref: str | None,
    assistant: Optional[SchemaAssistant] | None,
    existing_types: List[str],
    recommended_types: List[str],
    filtered_out: List[Dict[str, Any]],
) -> Dict[str, Any]:
    candidate_payload = [
        {
            "type": candidate.type,
            "score": candidate.score,
            "embeddingScore": candidate.embedding_score,
            "rerankScore": candidate.rerank_score,
            "why": candidate.why,
        }
        for candidate in candidates
    ]
    payload: Dict[str, Any] = {
        "primaryType": primary,
        "recommendedSchemaTypes": recommended_types,
        "existingSchemaTypes": existing_types,
        "alternatives": alternatives,
        "confidence": _confidence_for_primary(primary, candidates),
        "candidates": candidate_payload,
        "signals": features.signals,
        "recommendedProperties": recommendation.recommended,
        "presentProperties": list(recommendation.present.keys()),
        "missingProperties": recommendation.missing,
        "jsonld": jsonld,
        "filteredOutTypes": filtered_out,
        "modelsConfig": settings.raw,
    }
    if source_ref:
        payload["source"] = source_ref
    if assistant:
        info = {
            "provider": settings.models.llm.provider,
            "model": settings.models.llm.model_name,
            "used": bool(assistant.active()),
        }
        if assistant.last_type_suggestion:
            suggestion = assistant.last_type_suggestion
            info["typeSuggestion"] = {
                "primary": suggestion.primary,
                "alternatives": suggestion.alternatives,
                "confidence": suggestion.confidence,
                "explanation": suggestion.explanation,
            }
        if assistant.last_generated_description:
            info["generatedDescription"] = assistant.last_generated_description
        payload["llm"] = info
    elif settings.models.llm.enabled:
        payload["llm"] = {
            "provider": settings.models.llm.provider,
            "model": settings.models.llm.model_name,
            "used": False,
        }
    return payload


def _build_site_output(
    *,
    results: List[PageScore],
    settings: config.Settings,
    site_config: SiteScanConfig,
    assistant: Optional[SchemaAssistant] | None,
) -> Dict[str, Any]:
    scored = [result for result in results if result.status == "scored"]
    failed = [result for result in results if result.status != "scored"]
    rows = []
    for result in results:
        rows.append(
            {
                "url": result.url,
                "depth": result.depth,
                "status": result.status,
                "error": result.error,
                "primaryType": result.primary_type,
                "confidence": result.confidence,
                "recommendedSchemaTypes": result.recommended_types,
                "alternatives": result.alternative_types,
                "existingSchemaTypes": result.existing_types,
                "signals": result.signals,
            }
        )

    payload: Dict[str, Any] = {
        "mode": "site",
        "startUrl": site_config.start_url,
        "maxPages": site_config.max_pages,
        "maxDepth": site_config.max_depth,
        "includeSubdomains": site_config.include_subdomains,
        "pagesCrawled": len(results),
        "pagesScored": len(scored),
        "pagesFailed": len(failed),
        "results": rows,
        "modelsConfig": settings.raw,
    }
    if assistant:
        payload["llm"] = {
            "provider": settings.models.llm.provider,
            "model": settings.models.llm.model_name,
            "used": bool(assistant.active()),
        }
    elif settings.models.llm.enabled:
        payload["llm"] = {
            "provider": settings.models.llm.provider,
            "model": settings.models.llm.model_name,
            "used": False,
        }
    return payload


def _confidence_for_primary(primary: Optional[str], candidates: List[TypeCandidate]) -> float:
    if not primary:
        return 0.0
    for candidate in candidates:
        if candidate.type == primary:
            return candidate.score
    return 0.0


def _write_output(payload: Dict[str, Any], out_path: str) -> None:
    serialized = json.dumps(payload, indent=2, ensure_ascii=False)
    if out_path == "-":
        print(serialized)
        return
    path = Path(out_path).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(serialized, encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
