# Code Guidance

This document provides an overview of the Schema Suggester architecture, core modules, and instructions for extending the tool.

---

## Architectural Principles

The project follows a modular, strategy-based architecture inspired by **SOLID** principles:

- **Single Responsibility (SRP)**: Each module (e.g., `schema_graph.py`, `html_features.py`) handles a single, well-defined part of the analysis pipeline.
- **Open/Closed (OCP)**: The recommendation engine uses pluggable strategies (see `recommender_strategies.py`), allowing you to add new feature extractors or ranking policies without modifying the core `SchemaRecommender` class.
- **Dependency Inversion (DIP)**: High-level components depend on abstractions (Protocols), not concrete implementations.

---

## Core Pipeline

The analysis pipeline follows these steps:

1.  **Schema Loading** (`schema_graph.py`): Parses `schema-all.html` to build a bidirectional graph of types and properties.
2.  **Feature Extraction** (`html_features.py`): Scans the HTML for heuristics (prices, dates, buttons) and metadata (OpenGraph, existing JSON-LD).
3.  **Candidate Generation** (`embedding.py`):
    - Embeds the page features into a dense vector.
    - Performs a similarity search against all Schema.org types.
    - Falls back to a lexical/keyword-based search if `sentence-transformers` is unavailable.
4.  **Refinement & Policies** (`recommender_strategies.py`):
    - Applies URL path filtering (e.g., boosting `Product` on `/p/` pages).
    - Applies boost rules based on extracted feature flags.
    - (Optional) Consults an LLM for final type selection.
5.  **Property Recommendation** (`recommend.py`):
    - Resolves all valid properties for the chosen types (including inheritance).
    - Maps extracted features (e.g., price) to the correct Schema.org properties.
6.  **Rendering** (`render.py`): Composes the final JSON-LD block.

---

## Extending the Tool

### Adding New Feature Heuristics

To add a new signal (e.g., detecting a `SoftwareApplication`), modify `html_features.py`:

1.  Add a new detection function: `_detect_software(soup, text)`.
2.  Update the `extract()` function to set a flag: `flags["has_software_download"] = True`.
3.  Update `PageTypeBoostPolicy` in `recommender_strategies.py` to boost `SoftwareApplication` when that flag is present.

### Adding a New Policy

Policies can reorder or filter type candidates based on context.

1.  Create a new class in `recommender_strategies.py` that implements the `CandidatePolicy` protocol.
2.  Implement the `apply()` method to return a `CandidatePolicyResult`.
3.  Add your policy to the `SchemaRecommender` initialization in `cli/main.py`.

### Customizing JSON-LD Mapping

To map an extracted feature to a specific JSON-LD property, update `_build_property_values()` in `recommend.py`.

---

## Data Structures

### `FeatureSet`
A container for all data extracted from the HTML.
- `flags`: Boolean indicators (e.g., `has_price`).
- `values`: Extracted raw data (e.g., `{"price": "19.99"}`).
- `signals`: Human-readable strings explaining what was found.

### `TypeCandidate`
Represents a potential Schema.org type for the page.
- `score`: Combined score (0.0 to 1.0).
- `why`: List of reasons for this score.

---

## Best Practices

- **Offline Support**: Ensure any new logic works without an internet connection unless it's specifically for a remote service (like the URL fetcher or remote LLM).
- **Defensive Parsing**: HTML in the wild is messy. Always use `try/except` blocks and provide sensible defaults when parsing.
- **Type Safety**: Use Python type hints for all new code. Run `mypy` to verify.
