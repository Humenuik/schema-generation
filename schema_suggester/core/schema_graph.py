"""Schema graph builder for Schema.org vocabulary."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
import json
import logging
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set

from bs4 import BeautifulSoup
from bs4.element import Tag

LOGGER = logging.getLogger(__name__)


class SchemaGraphError(RuntimeError):
    """Raised when the schema graph cannot be constructed."""


@dataclass
class SchemaType:
    """Represents a Schema.org type node."""

    name: str
    parents: Set[str] = field(default_factory=set)
    children: Set[str] = field(default_factory=set)
    properties: Set[str] = field(default_factory=set)
    description: str = ""

    def to_json(self) -> Dict[str, Iterable[str]]:
        """Serialize the node to a JSON-compatible mapping."""
        return {
            "parents": sorted(self.parents),
            "children": sorted(self.children),
            "properties": sorted(self.properties),
            "description": self.description,
        }


class SchemaGraph:
    """Loads Schema.org hierarchy and property metadata from the summary HTML file."""

    def __init__(self, schema_html: str | Path, cache_path: str | Path | None = None) -> None:
        self.schema_html = Path(schema_html).expanduser().resolve()
        if not self.schema_html.exists():
            raise FileNotFoundError(f"Schema HTML not found: {self.schema_html}")
        self.cache_path = (
            Path(cache_path).expanduser().resolve()
            if cache_path
            else self.schema_html.with_suffix(".graph.json")
        )
        self.types: Dict[str, SchemaType] = {}
        self.metadata: Dict[str, str] = {}

    def load_or_build(self, force: bool = False) -> "SchemaGraph":
        """Load the cached graph if fresh, otherwise rebuild it."""
        cache_valid = False
        if self.cache_path.exists() and not force:
            try:
                cache_valid = self.cache_path.stat().st_mtime >= self.schema_html.stat().st_mtime
            except OSError as exc:  # pragma: no cover - filesystem issue
                LOGGER.warning("Failed to stat schema cache: %s", exc)
                cache_valid = False
        if cache_valid:
            LOGGER.debug("Loading schema graph from %s", self.cache_path)
            self._load_cache()
        else:
            LOGGER.info("Building schema graph from %s", self.schema_html)
            self._build()
            self._write_cache()
        return self

    # region public query helpers
    def get(self, type_name: str) -> SchemaType:
        try:
            return self.types[type_name]
        except KeyError as exc:
            raise SchemaGraphError(f"Unknown schema type: {type_name}") from exc

    def ancestors(self, type_name: str) -> List[str]:
        seen: Set[str] = set()
        queue: List[str] = list(self.get(type_name).parents)
        order: List[str] = []
        while queue:
            current = queue.pop(0)
            if current in seen:
                continue
            seen.add(current)
            order.append(current)
            queue.extend(self.get(current).parents)
        return order

    def descendants(self, type_name: str) -> List[str]:
        seen: Set[str] = set()
        queue: List[str] = list(self.get(type_name).children)
        order: List[str] = []
        while queue:
            current = queue.pop(0)
            if current in seen:
                continue
            seen.add(current)
            order.append(current)
            queue.extend(self.get(current).children)
        return order

    def inherited_properties(self, type_name: str) -> List[str]:
        props: Set[str] = set()
        node = self.get(type_name)
        props.update(node.properties)
        for ancestor in self.ancestors(type_name):
            props.update(self.get(ancestor).properties)
        return sorted(props)

    # endregion

    def _build(self) -> None:
        soup = self._load_html()
        type_map = self._parse_type_tree(soup)
        detail_map = self._parse_type_details(soup, type_map.keys())
        self.types = {}
        for type_name in sorted(type_map.keys() | detail_map.keys()):
            node = self.types.setdefault(type_name, SchemaType(name=type_name))
            data = type_map.get(type_name, {})
            node.parents.update(data.get("parents", set()))
            node.children.update(data.get("children", set()))
            detail = detail_map.get(type_name, {})
            node.properties.update(detail.get("properties", set()))
            if detail.get("description"):
                node.description = detail["description"]
        timestamp = datetime.utcnow().isoformat()
        self.metadata = {
            "source": str(self.schema_html),
            "generated_at": timestamp,
            "node_count": str(len(self.types)),
        }

    def _parse_type_tree(self, soup: BeautifulSoup) -> Dict[str, Dict[str, Set[str]]]:
        graph: Dict[str, Dict[str, Set[str]]] = {}
        for li in soup.select("li.tbranch"):
            anchor = li.find("a", title=True)
            if not anchor:
                continue
            type_name = anchor["title"].strip()
            children: Set[str] = set()
            for child in li.select(":scope > ul > li.tbranch"):
                child_anchor = child.find("a", title=True)
                if not child_anchor:
                    continue
                child_name = child_anchor["title"].strip()
                children.add(child_name)
                child_entry = graph.setdefault(child_name, {"parents": set(), "children": set()})
                child_entry.setdefault("parents", set()).add(type_name)
            entry = graph.setdefault(type_name, {"parents": set(), "children": set()})
            entry.setdefault("children", set()).update(children)
        return graph

    def _parse_type_details(
        self, soup: BeautifulSoup, type_names: Iterable[str]
    ) -> Dict[str, Dict[str, object]]:
        details: Dict[str, Dict[str, object]] = {}
        type_name_set = set(type_names)
        for h4 in soup.find_all("h4"):
            title = (h4.get("title") or h4.text or "").strip()
            if title not in type_name_set:
                continue
            record = details.setdefault(title, {"properties": set(), "description": ""})
            description = self._find_description(h4)
            if description:
                record["description"] = description
            list_tag = self._find_property_list(h4)
            if not list_tag:
                continue
            for link in list_tag.find_all("a", title=True):
                prop_name = link["title"].strip()
                cast_set = record.setdefault("properties", set())
                cast_set.add(prop_name)
        return details

    @staticmethod
    def _find_property_list(header: Tag) -> Optional[Tag]:
        node = header
        marker_found = False
        while node is not None:
            node = node.next_sibling
            if node is None:
                break
            if isinstance(node, str):
                if "Properties used on this type" in node:
                    marker_found = True
                    continue
                if not node.strip():
                    continue
                if not marker_found:
                    continue
            if isinstance(node, Tag):
                if marker_found and node.name == "ul":
                    return node
                if node.name == "ul" and not marker_found:
                    # Some builds render the marker as a <p> element; fall back to first UL.
                    return node
        return None

    @staticmethod
    def _find_description(header: Tag) -> str:
        node = header.next_sibling
        while node is not None:
            if isinstance(node, Tag) and node.name == "p":
                return node.get_text(
                    " ", strip=True
                )
            if isinstance(node, Tag) and node.name not in {"br", "meta"}:
                break
            if isinstance(node, str) and node.strip():
                break
            node = node.next_sibling
        return 

    def _load_html(self) -> BeautifulSoup:
        try:
            with self.schema_html.open("r", encoding="utf-8") as handle:
                return BeautifulSoup(handle, "lxml")
        except Exception as exc:  # pragma: no cover - parser specific
            raise SchemaGraphError(f"Failed to load schema HTML: {exc}") from exc

    def _write_cache(self) -> None:
        data = {
            "metadata": self.metadata,
            "types": {name: node.to_json() for name, node in self.types.items()},
        }
        with self.cache_path.open("w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2)

    def _load_cache(self) -> None:
        with self.cache_path.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)
        self.metadata = raw.get("metadata", {})
        self.types = {}
        for name, payload in raw["types"].items():
            self.types[name] = SchemaType(
                name=name,
                parents=set(payload.get("parents", [])),
                children=set(payload.get("children", [])),
                properties=set(payload.get("properties", [])),
                description=payload.get("description", ),
            )

    def to_dict(self) -> Dict[str, Dict[str, Iterable[str]]]:
        return {name: node.to_json() for name, node in self.types.items()}

