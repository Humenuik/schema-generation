# Schema Suggester

[![CI](https://github.com/your-org/schema-generation/actions/workflows/ci.yml/badge.svg)](https://github.com/your-org/schema-generation/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/release/python-3120/)

**Schema Suggester** is a powerful CLI tool that analyzes HTML pages and recommends the most appropriate [Schema.org](https://schema.org) structured data (JSON-LD). It uses a hybrid approach combining heuristic feature extraction, semantic embedding similarity, and optional LLM refinement to provide accurate, explainable suggestions.

---

## 🚀 Key Features

- **Hybrid Ranking Engine**: Combines rule-based heuristics with dense vector embeddings for high-accuracy type selection.
- **Full Schema.org Integration**: Builds a local graph of the entire Schema.org vocabulary (800+ types, 1400+ properties) from a single HTML summary.
- **Smart Property Recommendation**: Automatically suggests relevant properties based on type inheritance and extracts values directly from the page content.
- **Flexible Analysis Modes**: Supports single files, remote URLs, batch CSV processing, and full-site crawling.
- **LLM Refinement (Optional)**: Integrates with Ollama (or other providers) for advanced type reasoning and description generation.
- **Offline First**: Works entirely offline after the initial schema graph is built (unless using remote LLMs or fetching URLs).

---

## 🛠️ Quickstart

### 1. Install

```bash
# Clone the repository
git clone https://github.com/your-org/schema-generation.git
cd schema-generation

# Create a virtual environment
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# Install dependencies
pip install -e .

# Optional: Install sentence-transformers for better accuracy
pip install sentence-transformers torch --extra-index-url https://download.pytorch.org/whl/cpu
```

### 2. Prepare Schema Vocabulary

Download the latest Schema.org release summary:

```bash
curl -L https://schema.org/docs/schema_org_all.html -o schema-all.html
```

### 3. Run Analysis

```bash
# Analyze a remote URL
schema-suggester url https://example.com/products/widget-2000

# Analyze a local file
schema-suggester file ./page.html --out suggestions.json
```

---

## 📖 Documentation

- **[Usage Guide](USAGE.md)**: Detailed command-line options, batch processing, and site crawling.
- **[Code Guidance](CODE_GUIDANCE.md)**: Architectural overview, core modules, and extension points.
- **[Development & Contributing](DEVELOPMENT.md)**: Environment setup, testing, and coding standards.

---

## 📂 Project Structure

```text
schema_suggester/
├── cli/                # CLI entrypoints and argument parsing
├── core/               # Core business logic
│   ├── embedding.py    # Vector similarity and ranking
│   ├── html_features.py# Heuristic feature extraction
│   ├── recommend.py    # Property recommendation logic
│   ├── schema_graph.py # Schema.org vocabulary parser
│   └── ...             # Policies, renderers, and strategies
├── tests/              # Comprehensive test suite
└── config/             # Sample model configurations
```

---

## ⚖️ License

Distributed under the MIT License. See `LICENSE` for more information.
