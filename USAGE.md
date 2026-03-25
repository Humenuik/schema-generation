# Usage Guide

Schema Suggester provides several commands for analyzing single pages, lists of URLs, or entire websites.

---

## Global Options

These options apply to all commands:

| Option | Description |
|---|---|
| `--schema-html PATH` | Path to `schema-all.html` (auto-detected at repo root). |
| `--schema-cache PATH` | Path for the generated JSON graph (defaults to `.graph.json` beside the HTML). |
| `--config PATH` | Path to a YAML configuration file for model settings. |
| `--log-level LEVEL` | Set logging verbosity: `DEBUG`, `INFO`, `WARNING`, `ERROR` (default: `INFO`). |
| `--use-llm` | Force enable LLM-assisted refinement (overrides config). |
| `--skip-llm` | Force disable LLM usage (overrides config). |
| `--out PATH` | Path to write JSON output. Use `-` for stdout (default: `-`). |

---

## Commands

### `url` – Analyze a Remote Page

Fetches a URL and analyzes its content.

```bash
schema-suggester url https://example.com/products/widget-2000
```

**Options:**
- `--user-agent STRING`: HTTP User-Agent header (default: `schema-suggester/1.0`).

### `file` – Analyze a Local HTML File

Analyzes a local file on disk.

```bash
schema-suggester file ./page.html --base-url https://example.com/canonical-path
```

**Options:**
- `--base-url URL`: Provide a canonical URL for use in the generated JSON-LD.

### `batch` – Process a CSV of URLs

Reads a CSV file containing a list of URLs and processes them in sequence.

```bash
schema-suggester batch urls.csv --out results.json
```

**Requirements:**
- The CSV file **must** have a header row with a column named `url`.
- Other columns in the CSV are preserved in the output for each result.

**Options:**
- `--user-agent STRING`: HTTP User-Agent header.
- `--request-timeout FLOAT`: Timeout in seconds for each request (default: `20.0`).

### `site` – Crawl and Analyze a Website

Crawls a website starting from a base URL and analyzes every page found within scope.

```bash
schema-suggester site https://example.com --max-pages 50 --max-depth 2
```

**Options:**
- `--max-pages INT`: Maximum number of pages to crawl (default: `25`).
- `--max-depth INT`: Maximum link depth from the start URL (default: `2`).
- `--include-subdomains`: If set, the crawler will follow links to subdomains of the start URL.
- `--request-timeout FLOAT`: Timeout in seconds for each request.
- `--user-agent STRING`: HTTP User-Agent header.

---

## Configuration

You can customize the models and providers using a YAML configuration file.

### Sample `models.yaml`

```yaml
models:
  embeddings:
    model_name: "sentence-transformers/all-MiniLM-L6-v2"
  llm:
    enabled: true
    provider: "ollama"
    model_name: "llama3"
    endpoint: "http://localhost:11434"
  reranker:
    weight: 0.2
```

Specify the config file using the `--config` flag or the `SCHEMA_SUGGESTER_MODELS_CONFIG` environment variable.

---

## Output Format

The tool outputs a structured JSON object.

### Single Page Analysis

```json
{
  "primaryType": "Product",
  "recommendedSchemaTypes": ["Product"],
  "existingSchemaTypes": ["WebPage"],
  "alternatives": ["Offer", "IndividualProduct"],
  "confidence": 0.945,
  "signals": [
    "price detected $ 199.00",
    "call-to-action: add to cart"
  ],
  "recommendedProperties": ["name", "description", "image", "sku", "offers", ...],
  "presentProperties": ["name", "description", "url", "image", "offers"],
  "missingProperties": ["sku", "brand", "review"],
  "jsonld": {
    "@context": "https://schema.org",
    "@type": "Product",
    "name": "Widget 2000",
    "description": "...",
    "offers": {
      "@type": "Offer",
      "price": "199.00",
      "priceCurrency": "$"
    }
  }
}
```

### Site/Batch Analysis

For `site` and `batch` commands, the output is a collection of results:

```json
{
  "mode": "site",
  "startUrl": "https://example.com",
  "pagesCrawled": 25,
  "results": [
    {
      "url": "https://example.com/p1",
      "status": "scored",
      "primaryType": "Product",
      "confidence": 0.92
    },
    ...
  ]
}
```
