"""HTML feature extraction utilities."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
import re
from typing import Any, Dict, List, Optional, Set

from bs4 import BeautifulSoup
from readability import Document

LOGGER = logging.getLogger(__name__)

_WORD_RE = re.compile(r"[A-Za-z]{3,}")
_PRICE_RE = re.compile(r"(?P<currency>[$€£]|USD|EUR|GBP)\s?(?P<amount>\d{1,3}(?:[,\s]\d{3})*(?:\.\d{2})?)")
_RATING_RE = re.compile(r"(?P<value>\d\.\d|\d{1,2})\s*/\s*5")
_DATE_RE = re.compile(r"\b(20\d{2}|19\d{2})[-/](0?[1-9]|1[0-2])[-/](0?[1-9]|[12]\d|3[01])\b")
_BYLINE_RE = re.compile(r"^\s*by\s+(?P<author>[A-Z][A-Za-z\s\-']+)$", re.I)


@dataclass
class FeatureSet:
    """Lightweight container for features extracted from a web page."""

    title: Optional[str]
    description: Optional[str]
    text: str
    tokens: List[str]
    url: Optional[str]
    signals: List[str] = field(default_factory=list)
    flags: Dict[str, bool] = field(default_factory=dict)
    values: Dict[str, Any] = field(default_factory=dict)
    raw: Dict[str, Any] = field(default_factory=dict)

    def has(self, flag: str) -> bool:
        return self.flags.get(flag, False)


def extract(html: str, url: Optional[str] = None) -> FeatureSet:
    """Extract heuristics, signals, and metadata from HTML."""
    soup = BeautifulSoup(html, "lxml")
    title = _extract_title(soup)
    description = _extract_description(soup)
    og = _extract_open_graph(soup)
    twitter = _extract_twitter_cards(soup)
    main_text = _extract_main_text(html)
    tokens = _tokenize(main_text)
    flags: Dict[str, bool] = {}
    values: Dict[str, Any] = {}
    signals: List[str] = []

    author = _detect_author(soup, main_text)
    if author:
        values["author"] = author
        flags["has_author"] = True
        signals.append(f"author detected: {author}")

    published = _detect_publish_date(soup)
    if published:
        values["datePublished"] = published
        flags["has_date_published"] = True
        signals.append(f"publish date detected: {published}")

    price = _detect_price(soup, main_text)
    if price:
        values.update(price)
        flags["has_price"] = True
        signals.append(f"price detected {price['currency']} {price['price']}")

    if _detect_add_to_cart(soup, main_text):
        flags["has_add_to_cart"] = True
        signals.append("call-to-action: add to cart")

    rating = _detect_rating(soup, main_text)
    if rating:
        values.update(rating)
        flags["has_review"] = True
        flags["has_rating"] = True
        signals.append(f"rating {rating['ratingValue']} of 5")

    if _detect_review_count(soup, main_text):
        flags["has_review"] = True
        signals.append("review elements present")

    if _detect_address(soup):
        flags["has_address"] = True
        signals.append("postal address found")

    if _detect_opening_hours(soup):
        flags["has_opening_hours"] = True
        signals.append("opening hours found")

    event = _detect_event_details(soup, main_text)
    if event:
        flags["has_event_date"] = True
        values.update(event)
        signals.append("event schedule detected")

    recipe = _detect_recipe(soup, main_text)
    if recipe:
        if recipe.get("has_ingredients"):
            flags["has_ingredients"] = True
        if recipe.get("has_instructions"):
            flags["has_instructions"] = True
        signals.extend(recipe.get("signals", []))

    faq = _detect_faq(soup)
    if faq:
        flags["has_faq"] = True
        signals.append("faq pattern detected")

    if _detect_article(main_text):
        flags["has_article_body"] = True
        signals.append("long-form article body")

    if og.get("type") == "video.other" or soup.find("video"):
        flags["has_video"] = True
        signals.append("video content referenced")

    if _detect_item_list(soup):
        flags["has_item_list"] = True
        signals.append("list/grid layout detected")

    jsonld, jsonld_types = _extract_jsonld_structured_data(soup)
    if jsonld_types:
        flags["has_existing_structured_data"] = True
        signals.append(f"existing JSON-LD types: {', '.join(sorted(jsonld_types))}")

    raw = {
        "open_graph": og,
        "twitter": twitter,
        "jsonld": jsonld,
        "jsonld_types": sorted(jsonld_types),
    }

    return FeatureSet(
        title=title,
        description=description,
        text=main_text,
        tokens=tokens,
        url=url,
        signals=signals,
        flags=flags,
        values=values,
        raw=raw,
    )


def _extract_title(soup: BeautifulSoup) -> Optional[str]:
    if soup.title and soup.title.string:
        return soup.title.string.strip()
    h1 = soup.find("h1")
    return h1.get_text(strip=True) if h1 else None


def _extract_description(soup: BeautifulSoup) -> Optional[str]:
    meta = soup.find("meta", attrs={"name": "description"})
    if meta and meta.get("content"):
        return meta["content"].strip()
    return None


def _extract_open_graph(soup: BeautifulSoup) -> Dict[str, str]:
    data: Dict[str, str] = {}
    for tag in soup.find_all("meta", attrs={"property": re.compile(r"^og:")}):
        prop = tag.get("property")
        content = tag.get("content")
        if prop and content:
            data[prop[3:]] = content.strip()
    return data


def _extract_twitter_cards(soup: BeautifulSoup) -> Dict[str, str]:
    data: Dict[str, str] = {}
    for tag in soup.find_all("meta", attrs={"name": re.compile(r"^twitter:")}):
        name = tag.get("name")
        content = tag.get("content")
        if name and content:
            data[name.split(":", 1)[1]] = content.strip()
    return data


def _extract_main_text(html: str) -> str:
    try:
        main_html = Document(html).summary(html_partial=True)
        main_soup = BeautifulSoup(main_html, "lxml")
        text = main_soup.get_text(" ", strip=True)
        return text or BeautifulSoup(html, "lxml").get_text(" ", strip=True)
    except Exception as exc:  # pragma: no cover
        LOGGER.debug("Readability failed: %s", exc)
        return BeautifulSoup(html, "lxml").get_text(" ", strip=True)


def _tokenize(text: str) -> List[str]:
    return [match.group(0).lower() for match in _WORD_RE.finditer(text)]


def _detect_author(soup: BeautifulSoup, text: str) -> Optional[str]:
    author_meta = soup.find("meta", attrs={"name": "author"})
    if author_meta and author_meta.get("content"):
        return author_meta["content"].strip()
    node = soup.select_one("[itemprop=author]")
    if node:
        return node.get_text(strip=True)
    for element in soup.find_all(["p", "span", "div"], string=_BYLINE_RE):
        match = _BYLINE_RE.match(element.get_text(strip=True))
        if match:
            return match.group("author").strip()
    lines = text.splitlines()
    for line in lines[:3]:
        match = _BYLINE_RE.match(line.strip())
        if match:
            return match.group("author").strip()
    return None


def _detect_publish_date(soup: BeautifulSoup) -> Optional[str]:
    time_tag = soup.find("time", attrs={"datetime": True})
    if time_tag:
        return time_tag["datetime"]
    date_meta = soup.find("meta", attrs={"itemprop": "datePublished"})
    if date_meta and date_meta.get("content"):
        return date_meta["content"].strip()
    date_node = soup.find(attrs={"itemprop": "datePublished"})
    if date_node and date_node.get_text(strip=True):
        return date_node.get_text(strip=True)
    return None


def _detect_price(soup: BeautifulSoup, text: str) -> Optional[Dict[str, str]]:
    price_node = soup.select_one("[itemprop=price]") or soup.find(class_=re.compile("price", re.I))
    if price_node:
        value = price_node.get_text(strip=True)
        match = _PRICE_RE.search(value)
        if match:
            return {"price": match.group("amount"), "currency": match.group("currency")}
    match = _PRICE_RE.search(text)
    if match:
        return {"price": match.group("amount"), "currency": match.group("currency")}
    return None


def _detect_add_to_cart(soup: BeautifulSoup, text: str) -> bool:
    cart_texts = {"add to cart", "buy now", "purchase", "book now"}
    text_lower = text.lower()
    if any(phrase in text_lower for phrase in cart_texts):
        return True
    buttons = soup.find_all(["button", "a"], string=re.compile(r"add to cart|buy now", re.I))
    return bool(buttons)


def _detect_rating(soup: BeautifulSoup, text: str) -> Optional[Dict[str, Any]]:
    rating_node = soup.select_one("[itemprop=ratingValue]")
    if rating_node and rating_node.get_text(strip=True):
        value = rating_node.get_text(strip=True)
        return {"ratingValue": value}
    match = _RATING_RE.search(text)
    if match:
        return {"ratingValue": match.group("value")}
    return None


def _detect_review_count(soup: BeautifulSoup, text: str) -> bool:
    if soup.select_one("[itemprop=review]", recursive=True) or soup.find(class_=re.compile("review", re.I)):
        return True
    return "review" in text.lower()


def _detect_address(soup: BeautifulSoup) -> bool:
    if soup.find(attrs={"itemprop": "streetAddress"}):
        return True
    address = soup.find("address")
    return bool(address and address.get_text(strip=True))


def _detect_opening_hours(soup: BeautifulSoup) -> bool:
    return bool(soup.find(attrs={"itemprop": "openingHours"}) or soup.find(string=re.compile(r"Mon|Tue|Wed|Thu|Fri", re.I)))


def _detect_event_details(soup: BeautifulSoup, text: str) -> Dict[str, Any]:
    details: Dict[str, Any] = {}
    start = soup.find(attrs={"itemprop": "startDate"})
    end = soup.find(attrs={"itemprop": "endDate"})
    if start and start.get("content"):
        details["startDate"] = start["content"]
    if end and end.get("content"):
        details["endDate"] = end["content"]
    if not details:
        match = _DATE_RE.search(text)
        if match:
            details["startDate"] = match.group(0)
    return details


def _detect_recipe(soup: BeautifulSoup, text: str) -> Dict[str, Any]:
    signals: List[str] = []
    has_ingredients = bool(soup.find(attrs={"itemprop": "recipeIngredient"}))
    has_instructions = bool(soup.find(attrs={"itemprop": "recipeInstructions"}))
    text_lower = text.lower()
    if "ingredients" in text_lower:
        has_ingredients = True
    if "instructions" in text_lower or "directions" in text_lower:
        has_instructions = True
    if has_ingredients:
        signals.append("ingredients list detected")
    if has_instructions:
        signals.append("instructions detected")
    return {
        "has_ingredients": has_ingredients,
        "has_instructions": has_instructions,
        "signals": signals,
    }


def _detect_faq(soup: BeautifulSoup) -> bool:
    faq_blocks = soup.find_all(class_=re.compile(r"faq", re.I))
    question_tags = soup.find_all(string=re.compile(r"question", re.I))
    answer_tags = soup.find_all(string=re.compile(r"answer", re.I))
    return bool(faq_blocks or (question_tags and answer_tags))


def _detect_article(text: str) -> bool:
    return len(text.split()) > 400


def _detect_item_list(soup: BeautifulSoup) -> bool:
    if soup.select_one('[itemtype*="ItemList"]'):
        return True
    for ul in soup.find_all(["ul", "ol"]):
        if len(ul.find_all("li", recursive=False)) >= 8:
            return True
    return False


def _extract_jsonld_structured_data(soup: BeautifulSoup) -> tuple[List[Any], Set[str]]:
    payloads: List[Any] = []
    types: Set[str] = set()
    for script in soup.find_all("script", attrs={"type": re.compile("application/(ld\\+json|json)", re.I)}):
        if not script.string:
            continue
        try:
            data = json.loads(script.string)
        except json.JSONDecodeError:
            continue
        payloads.append(data)
        types.update(_collect_types(data))
    return payloads, types


def _collect_types(node: Any) -> Set[str]:
    found: Set[str] = set()
    if isinstance(node, dict):
        value = node.get("@type")
        if isinstance(value, str):
            found.add(value)
        elif isinstance(value, list):
            found.update([item for item in value if isinstance(item, str)])
        for child in node.values():
            found.update(_collect_types(child))
    elif isinstance(node, list):
        for item in node:
            found.update(_collect_types(item))
    return found
