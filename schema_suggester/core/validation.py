"""Input and output validation utilities."""
from __future__ import annotations

import re
from typing import Any, Dict, List
from urllib.parse import urlparse

# Max HTML size accepted for processing (10 MB)
MAX_HTML_BYTES = 10 * 1024 * 1024

# Allowed URL schemes
_ALLOWED_SCHEMES = {"http", "https"}

# Required top-level JSON-LD context
_SCHEMA_ORG_CONTEXT = "https://schema.org"

# Simple check: @type must be a non-empty string or list of strings
_TYPE_RE = re.compile(r"^[A-Z][A-Za-z]+$")


class ValidationError(ValueError):
    """Raised when input or output fails validation."""


def validate_url(url: str) -> str:
    """Return *url* if valid, else raise :class:`ValidationError`.

    Checks:
    - Non-empty string
    - Parseable by urlparse
    - Scheme is http or https
    - Netloc (host) is present
    """
    if not url or not isinstance(url, str):
        raise ValidationError("URL must be a non-empty string")
    url = url.strip()
    try:
        parsed = urlparse(url)
    except Exception as exc:
        raise ValidationError(f"Malformed URL: {exc}") from exc
    if parsed.scheme not in _ALLOWED_SCHEMES:
        raise ValidationError(
            f"URL scheme {parsed.scheme!r} is not allowed; must be http or https"
        )
    if not parsed.netloc:
        raise ValidationError("URL must include a hostname")
    return url


def validate_html(html: str, *, source: str = "<unknown>") -> str:
    """Return *html* if within acceptable size limits, else raise :class:`ValidationError`."""
    if not isinstance(html, str):
        raise ValidationError(f"HTML from {source!r} must be a string, got {type(html).__name__}")
    size = len(html.encode("utf-8", errors="replace"))
    if size > MAX_HTML_BYTES:
        mb = size / (1024 * 1024)
        raise ValidationError(
            f"HTML from {source!r} is {mb:.1f} MB, which exceeds the {MAX_HTML_BYTES // (1024*1024)} MB limit"
        )
    return html


def validate_jsonld(jsonld: Dict[str, Any]) -> List[str]:
    """Validate a JSON-LD dict and return a list of warning strings (empty = valid).

    Checks:
    - ``@context`` contains ``schema.org``
    - ``@type`` is present and matches Schema.org naming convention
    """
    warnings: List[str] = []

    if not isinstance(jsonld, dict):
        warnings.append("JSON-LD output is not a dict")
        return warnings

    if not jsonld:
        return warnings  # Empty output is acceptable (no recommendation)

    context = jsonld.get("@context", "")
    if isinstance(context, str) and _SCHEMA_ORG_CONTEXT not in context:
        warnings.append(f"@context {context!r} does not reference schema.org")
    elif isinstance(context, list) and not any(_SCHEMA_ORG_CONTEXT in str(c) for c in context):
        warnings.append("@context list does not reference schema.org")

    type_val = jsonld.get("@type")
    if type_val is None:
        warnings.append("JSON-LD output is missing @type")
    elif isinstance(type_val, str):
        if not _TYPE_RE.match(type_val):
            warnings.append(f"@type {type_val!r} does not match Schema.org naming convention")
    elif isinstance(type_val, list):
        for t in type_val:
            if not isinstance(t, str) or not _TYPE_RE.match(t):
                warnings.append(f"@type item {t!r} does not match Schema.org naming convention")
    else:
        warnings.append(f"@type must be a string or list, got {type(type_val).__name__}")

    return warnings
