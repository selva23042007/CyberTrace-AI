"""Adaptive adapter for Synthetic Website B (dynamic data-role/data-sku card layout)."""

from __future__ import annotations

from typing import Any

from app.security.ssrf import validate_navigation_url
from app.websites.base import (
    WebsiteAdapter,
    find_first_by_attr,
    node_text,
    parse_html_nodes,
)


class EcommerceAdapterB(WebsiteAdapter):
    adapter_id = "ecommerce_b"
    display_name = "NovaMart Hub (Site B)"
    target_domain = "novamart-test.example.org"
    layout_description = "Category-nav card layout using data-sku, data-role, and data-field."

    def validate_target(self, url: str) -> bool:
        validate_navigation_url(url, approved_domains={self.target_domain})
        return True

    def discover_structure(self, html: str) -> dict[str, Any]:
        nodes = parse_html_nodes(html)
        has_cards = any(n["attrs"].get("data-layout") == "cards" for n in nodes)
        has_vendor = any(n["attrs"].get("data-role") == "vendor-card" for n in nodes)
        return {
            "layout_type": "dynamic_cards" if has_cards else "fallback_generic",
            "has_vendor_card": has_vendor,
            "selector_strategy": "primary_data_attr" if has_cards else "fallback_heading",
        }

    def extract_product_list(self, html: str, source_url: str) -> list[dict[str, str]]:
        nodes = parse_html_nodes(html)
        names = [
            node_text(n)
            for n in nodes
            if n["attrs"].get("data-field") == "name" and node_text(n)
        ]
        prices = [
            node_text(n)
            for n in nodes
            if n["attrs"].get("data-field") == "price" and node_text(n)
        ]
        categories = [
            node_text(n)
            for n in nodes
            if n["attrs"].get("data-field") == "category" and node_text(n)
        ]
        summaries = [
            node_text(n)
            for n in nodes
            if n["attrs"].get("data-field") == "summary" and node_text(n)
        ]
        skus = [n["attrs"]["data-sku"] for n in nodes if "data-sku" in n["attrs"]]
        if not names:
            names = [node_text(n) for n in nodes if n["tag"] == "h3" and node_text(n)]
        items: list[dict[str, str]] = []
        for idx, name in enumerate(names):
            items.append(
                {
                    "sku": skus[idx] if idx < len(skus) else "unresolved",
                    "name": name,
                    "price": prices[idx] if idx < len(prices) else "unresolved",
                    "category": categories[idx] if idx < len(categories) else "unresolved",
                    "description": summaries[idx] if idx < len(summaries) else "",
                    "source_url": source_url,
                }
            )
        return items

    def extract_product_details(self, html: str, source_url: str) -> dict[str, Any]:
        products = self.extract_product_list(html, source_url)
        return products[0] if products else {"unresolved_fields": ["product"]}

    def extract_seller_information(self, html: str, source_url: str) -> dict[str, str]:
        nodes = parse_html_nodes(html)
        vendor = find_first_by_attr(nodes, "data-field", "vendor-name") or "unresolved"
        domain = find_first_by_attr(nodes, "data-field", "vendor-domain") or self.target_domain
        return {"seller_name": vendor, "seller_domain": domain, "source_url": source_url}

    def extract_contact_information(self, html: str, source_url: str) -> dict[str, str]:
        nodes = parse_html_nodes(html)
        email = find_first_by_attr(nodes, "data-field", "support-email") or "unresolved"
        phone = find_first_by_attr(nodes, "data-field", "support-phone") or "unresolved"
        return {"email": email, "phone": phone, "source_url": source_url}
