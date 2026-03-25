"""Product-specific feature extractor."""
from __future__ import annotations

import re
from typing import Optional

from bs4 import BeautifulSoup

from schema_suggester.core.html_features import FeatureSet

# Common SKU/MPN patterns: alphanumeric codes with optional dashes
_SKU_RE = re.compile(r"\b(?:SKU|Item\s*#?|Model\s*#?|Part\s*#?|MPN)[:\s#]*([A-Z0-9][\w\-]{2,20})\b", re.I)
_GTIN_RE = re.compile(r"\b(?:UPC|EAN|GTIN|Barcode)[:\s]*(\d{8,14})\b", re.I)
_CURRENCY_MAP = {
    "$": "USD",
    "€": "EUR",
    "£": "GBP",
    "USD": "USD",
    "EUR": "EUR",
    "GBP": "GBP",
}


class ProductExtractor:
    """Augments FeatureSet with product-specific signals: SKU, brand, GTIN, availability."""

    def extract(self, soup: BeautifulSoup, features: FeatureSet) -> None:
        self._extract_sku(soup, features)
        self._extract_brand(soup, features)
        self._extract_gtin(soup, features)
        self._extract_availability(soup, features)
        self._extract_currency_code(features)
        self._extract_condition(soup, features)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _extract_sku(self, soup: BeautifulSoup, features: FeatureSet) -> None:
        if "sku" in features.values:
            return
        node = soup.find(attrs={"itemprop": "sku"}) or soup.find(attrs={"itemprop": "productID"})
        if node:
            value = node.get("content") or node.get_text(strip=True)
            if value:
                features.values["sku"] = value
                features.signals.append(f"sku detected: {value}")
                return
        # Try common CSS class/id patterns
        candidate = (
            soup.find(class_=re.compile(r"\bsku\b", re.I))
            or soup.find(id=re.compile(r"\bsku\b", re.I))
        )
        if candidate:
            text = candidate.get_text(strip=True)
            # Try to extract just the code portion if text includes a label like "SKU: ABC-123"
            m = _SKU_RE.search(text)
            if m:
                features.values["sku"] = m.group(1)
                features.signals.append(f"sku detected: {m.group(1)}")
                return
            if text and len(text) <= 30:
                features.values["sku"] = text
                features.signals.append(f"sku detected: {text}")
                return
        # Regex scan of page text
        match = _SKU_RE.search(features.text)
        if match:
            features.values["sku"] = match.group(1)
            features.signals.append(f"sku detected: {match.group(1)}")

    def _extract_brand(self, soup: BeautifulSoup, features: FeatureSet) -> None:
        if "brand" in features.values:
            return
        node = soup.find(attrs={"itemprop": "brand"})
        if node:
            name_node = node.find(attrs={"itemprop": "name"}) if node.name != "meta" else None
            value: Optional[str] = None
            if name_node:
                value = name_node.get_text(strip=True)
            elif node.name == "meta":
                value = node.get("content", "").strip()
            else:
                value = node.get_text(strip=True)
            if value:
                features.values["brand"] = value
                features.signals.append(f"brand detected: {value}")
                return
        # og:brand or twitter:brand
        og_brand = features.raw.get("open_graph", {}).get("brand")
        if og_brand:
            features.values["brand"] = og_brand
            features.signals.append(f"brand detected from og:brand: {og_brand}")

    def _extract_gtin(self, soup: BeautifulSoup, features: FeatureSet) -> None:
        for attr in ("gtin13", "gtin8", "gtin14", "gtin"):
            node = soup.find(attrs={"itemprop": attr})
            if node:
                value = node.get("content") or node.get_text(strip=True)
                if value:
                    features.values["gtin"] = value
                    features.signals.append(f"gtin detected: {value}")
                    return
        match = _GTIN_RE.search(features.text)
        if match:
            features.values["gtin"] = match.group(1)
            features.signals.append(f"gtin detected: {match.group(1)}")

    def _extract_availability(self, soup: BeautifulSoup, features: FeatureSet) -> None:
        if "availability" in features.values:
            return
        node = soup.find(attrs={"itemprop": "availability"})
        if node:
            value = node.get("content") or node.get_text(strip=True)
            if value:
                features.values["availability"] = value
                features.flags["has_availability"] = True
                return
        text_lower = features.text.lower()
        if "in stock" in text_lower or "add to cart" in text_lower or "buy now" in text_lower:
            features.values["availability"] = "https://schema.org/InStock"
            features.flags["has_availability"] = True
        elif "out of stock" in text_lower or "sold out" in text_lower:
            features.values["availability"] = "https://schema.org/OutOfStock"
            features.flags["has_availability"] = True
        elif "pre-order" in text_lower or "preorder" in text_lower:
            features.values["availability"] = "https://schema.org/PreOrder"
            features.flags["has_availability"] = True

    def _extract_currency_code(self, features: FeatureSet) -> None:
        """Normalise the raw currency symbol/code to ISO 4217."""
        raw = features.values.get("currency")
        if raw and raw in _CURRENCY_MAP:
            features.values["priceCurrency"] = _CURRENCY_MAP[raw]

    def _extract_condition(self, soup: BeautifulSoup, features: FeatureSet) -> None:
        node = soup.find(attrs={"itemprop": "itemCondition"})
        if node:
            value = node.get("content") or node.get_text(strip=True)
            if value:
                features.values["itemCondition"] = value
                return
        text_lower = features.text.lower()
        if "new condition" in text_lower or "brand new" in text_lower:
            features.values["itemCondition"] = "https://schema.org/NewCondition"
        elif "used condition" in text_lower or "pre-owned" in text_lower or "refurbished" in text_lower:
            features.values["itemCondition"] = "https://schema.org/UsedCondition"
