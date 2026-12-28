"""Common contract for adaptive, authorized synthetic e-commerce website adapters."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime
from html.parser import HTMLParser
from typing import Any


class _TagCollector(HTMLParser):
    """Lightweight stdlib HTML parser extracting tags, attributes, and inner text."""

    def __init__(self) -> None:
        super().__init__()
        self.nodes: list[dict[str, Any]] = []
        self._stack: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        node = {
            "tag": tag.lower(),
            "attrs": {k.lower(): (v or "") for k, v in attrs},
            "text": [],
        }
        self.nodes.append(node)
        self._stack.append(node)

    def handle_endtag(self, tag: str) -> None:
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i]["tag"] == tag.lower():
                del self._stack[i:]
                break

    def handle_data(self, data: str) -> None:
        cleaned = data.strip()
        if cleaned:
            for node in self._stack:
                node["text"].append(cleaned)


def parse_html_nodes(html: str) -> list[dict[str, Any]]:
    parser = _TagCollector()
    parser.feed(html)
    return parser.nodes


def node_text(node: dict[str, Any]) -> str:
    return " ".join(node["text"]).strip()


def find_first_by_class(nodes: list[dict[str, Any]], cls_name: str) -> str | None:
    for n in nodes:
        classes = n["attrs"].get("class", "").split()
        if cls_name in classes:
            val = node_text(n)
            if val:
                return val
    return None


def find_first_by_attr(
    nodes: list[dict[str, Any]], attr: str, value: str
) -> str | None:
    for n in nodes:
        if n["attrs"].get(attr) == value:
            val = node_text(n)
            if val:
                return val
    return None


@dataclass(frozen=True)
class ExtractedWebsiteItem:
    field_name: str
    extracted_value: str
    source_url: str
    source_page_title: str
    adapter_id: str
    classification: str = "directly_observed"
    validation_status: str = "validated"
    extracted_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(frozen=True)
class AdapterHealth:
    adapter_id: str
    target_domain: str
    available: bool
    status: str
    detail: str


class WebsiteAdapter(ABC):
    """Adaptive website extraction contract for explicitly authorized test websites."""

    adapter_id: str
    display_name: str
    target_domain: str
    layout_description: str = ""

    @abstractmethod
    def validate_target(self, url: str) -> bool: ...

    @abstractmethod
    def discover_structure(self, html: str) -> dict[str, Any]: ...

    @abstractmethod
    def extract_product_list(self, html: str, source_url: str) -> list[dict[str, str]]: ...

    @abstractmethod
    def extract_product_details(self, html: str, source_url: str) -> dict[str, Any]: ...

    @abstractmethod
    def extract_seller_information(self, html: str, source_url: str) -> dict[str, str]: ...

    @abstractmethod
    def extract_contact_information(self, html: str, source_url: str) -> dict[str, str]: ...

    def capture_evidence(self, html: str, source_url: str) -> dict[str, Any]:
        nodes = parse_html_nodes(html)
        title = next(
            (node_text(n) for n in nodes if n["tag"] == "title" and node_text(n)),
            "Untitled Synthetic Page",
        )
        return {
            "source_url": source_url,
            "page_title": title,
            "adapter_id": self.adapter_id,
            "structure": self.discover_structure(html),
            "products": self.extract_product_list(html, source_url),
            "seller": self.extract_seller_information(html, source_url),
            "contact": self.extract_contact_information(html, source_url),
            "captured_at": datetime.now(UTC).isoformat(),
        }

    def get_interaction_status(self) -> AdapterHealth:
        return AdapterHealth(
            adapter_id=self.adapter_id,
            target_domain=self.target_domain,
            available=True,
            status="ready",
            detail=f"Adaptive parser ready for authorized domain '{self.target_domain}'.",
        )
