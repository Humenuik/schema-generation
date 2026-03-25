# Development & Contributing

This document outlines the development workflow, testing procedures, and coding standards for the Schema Suggester project.

---

## Environment Setup

1.  **Python Version**: Ensure you have Python 3.12 or higher installed.
2.  **Virtual Environment**:
    ```bash
    python -m venv .venv
    # Windows
    .venv\Scripts\activate
    # Unix
    source .venv/bin/activate
    ```
3.  **Dependencies**:
    ```bash
    pip install -e ".[dev]"
    ```
    This installs the package in editable mode along with development tools (pytest, ruff, black, mypy).

---

## Core Dependencies

- **`beautifulsoup4`**: Main HTML parsing library.
- **`lxml`**: High-performance XML/HTML parser backend for BeautifulSoup.
- **`readability-lxml`**: Extracts the "main" content from cluttered web pages.
- **`rapidfuzz`**: Rapid fuzzy string matching for lexical similarity.
- **`sentence-transformers` (Optional)**: Provides high-accuracy semantic embeddings for type ranking.

---

## Coding Standards

The project enforces high code quality standards:

- **Type Hints**: Use type hints for all function signatures and variable declarations.
- **Formatting**: Use `black` for code formatting.
- **Linting**: Use `ruff` for linting and import sorting.
- **Static Analysis**: Run `mypy --strict schema_suggester` to verify type correctness.

Run all checks before submitting a pull request:
```bash
ruff check .
black .
mypy --strict schema_suggester
```

---

## Testing

We use `pytest` for all tests.

- **Unit Tests**: Test individual components in isolation.
- **Integration Tests**: Verify the full analysis pipeline using sample HTML files.

Run tests with coverage:
```bash
pytest --cov=schema_suggester --cov-report=term-missing
```

### Adding Test Fixtures
When adding support for a new schema type, add a sample HTML file to `schema_suggester/tests/fixtures/` and create a corresponding test case to verify the extraction and ranking logic.

---

## Continuous Integration (CI)

Our GitHub Actions workflow automatically runs:
1.  **Linter**: `ruff check` and `black --check`.
2.  **Type Checker**: `mypy`.
3.  **Tests**: `pytest` across supported Python versions.

All CI checks must pass before merging.

---

## Commit Guidelines

We follow [Conventional Commits](https://www.conventionalcommits.org/):

- `feat`: A new feature.
- `fix`: A bug fix.
- `docs`: Documentation changes.
- `refactor`: Code change that neither fixes a bug nor adds a feature.
- `test`: Adding missing tests or correcting existing tests.

---

## Repository Guidelines

- **Schema Source**: Keep `schema-all.html` in the repository root as the canonical reference.
- **Cache Files**: Never commit `.graph.json` or other large generated artifacts; ensure they are in `.gitignore`.
- **Security**: Never commit API keys or sensitive configurations. Use `.env` or environment variables for local testing.
