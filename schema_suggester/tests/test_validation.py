"""Tests for input/output validation utilities."""
from __future__ import annotations

import pytest

from schema_suggester.core.validation import (
    ValidationError,
    validate_html,
    validate_jsonld,
    validate_url,
    MAX_HTML_BYTES,
)


class TestValidateUrl:
    def test_valid_http(self) -> None:
        assert validate_url("http://example.com/page") == "http://example.com/page"

    def test_valid_https(self) -> None:
        assert validate_url("https://example.com/product?id=1") == "https://example.com/product?id=1"

    def test_strips_whitespace(self) -> None:
        assert validate_url("  https://example.com  ") == "https://example.com"

    def test_rejects_empty(self) -> None:
        with pytest.raises(ValidationError):
            validate_url("")

    def test_rejects_ftp(self) -> None:
        with pytest.raises(ValidationError, match="not allowed"):
            validate_url("ftp://example.com/file")

    def test_rejects_no_host(self) -> None:
        with pytest.raises(ValidationError, match="hostname"):
            validate_url("https://")

    def test_rejects_non_string(self) -> None:
        with pytest.raises(ValidationError):
            validate_url(None)  # type: ignore[arg-type]


class TestValidateHtml:
    def test_valid_html(self) -> None:
        html = "<html><body><p>Hello</p></body></html>"
        assert validate_html(html) == html

    def test_rejects_oversized_html(self) -> None:
        big_html = "x" * (MAX_HTML_BYTES + 1)
        with pytest.raises(ValidationError, match="MB"):
            validate_html(big_html, source="test")

    def test_rejects_non_string(self) -> None:
        with pytest.raises(ValidationError, match="must be a string"):
            validate_html(123)  # type: ignore[arg-type]

    def test_source_appears_in_error(self) -> None:
        with pytest.raises(ValidationError, match="test-source"):
            validate_html(123, source="test-source")  # type: ignore[arg-type]


class TestValidateJsonld:
    def test_empty_dict_is_ok(self) -> None:
        assert validate_jsonld({}) == []

    def test_valid_product(self) -> None:
        ld = {
            "@context": "https://schema.org",
            "@type": "Product",
            "name": "Widget",
        }
        assert validate_jsonld(ld) == []

    def test_warns_missing_type(self) -> None:
        ld = {"@context": "https://schema.org", "name": "Widget"}
        warnings = validate_jsonld(ld)
        assert any("@type" in w for w in warnings)

    def test_warns_wrong_context(self) -> None:
        ld = {"@context": "http://example.com/vocab", "@type": "Product"}
        warnings = validate_jsonld(ld)
        assert any("schema.org" in w for w in warnings)

    def test_warns_invalid_type_name(self) -> None:
        ld = {"@context": "https://schema.org", "@type": "product"}  # lowercase
        warnings = validate_jsonld(ld)
        assert any("naming convention" in w for w in warnings)

    def test_list_type_valid(self) -> None:
        ld = {"@context": "https://schema.org", "@type": ["Product", "Thing"]}
        assert validate_jsonld(ld) == []

    def test_non_dict_input(self) -> None:
        warnings = validate_jsonld("not a dict")  # type: ignore[arg-type]
        assert warnings
