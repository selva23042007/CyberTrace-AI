"""Adaptive adapter for Synthetic Website A (traditional table/catalogue layout)."""

from __future__ import annotations

from typing import Any

from app.security.ssrf import validate_navigation_url
from app.websites.base import (
    WebsiteAdapter,
    find_first_by_class,
    node_text,
    parse_html_nodes,
)


class EcommerceAdapterA(WebsiteAdapter):
    adapter_id = "ecommerce_a"
    display_name = "ApexDemo Catalogue (Site A)"
    target_domain = "apexdemo-test.example.org"
    layout_description = "Traditional HTML table catalogue with .product-row and .seller-box."

    def validate_target(self, url: str) -> bool:
        validate_navigation_url(url, approved_domains={self.target_domain})
        return True

    def discover_structure(self, html: str) -> dict[str, Any]:
        nodes = parse_html_nodes(html)
        has_table = any("product-grid" in n["attrs"].get("class", "").split() for n in nodes)
        has_seller = any("seller-box" in n["attrs"].get("class", "").split() for n in nodes)
        return {
            "layout_type": "table_catalogue" if has_table else "fallback_generic",
            "has_seller_box": has_seller,
            "selector_strategy": "primary_class" if has_table else "fallback_heading",
        }

    def extract_product_list(self, html: str, source_url: str) -> list[dict[str, str]]:
        nodes = parse_html_nodes(html)
        titles = [
            node_text(n)
            for n in nodes
            if "product-title" in n["attrs"].get("class", "").split() and node_text(n)
        ]
        prices = [
            node_text(n)
            for n in nodes
            if "product-price" in n["attrs"].get("class", "").split() and node_text(n)
        ]
        categories = [
            node_text(n)
            for n in nodes
            if "product-category" in n["attrs"].get("class", "").split() and node_text(n)
        ]
        descs = [
            node_text(n)
            for n in nodes
            if "product-desc" in n["attrs"].get("class", "").split() and node_text(n)
        ]
        if not titles:
            # Bounded fallback selector when table class changes.
            titles = [node_text(n) for n in nodes if n["tag"] == "h1" and node_text(n)]
        items: list[dict[str, str]] = []
        for idx, title in enumerate(titles):
            items.append(
                {
                    "name": title,
                    "price": prices[idx] if idx < len(prices) else "unresolved",
                    "category": categories[idx] if idx < len(categories) else "unresolved",
                    "description": descs[idx] if idx < len(descs) else "",
                    "source_url": source_url,
                }
            )
        return items

    def extract_product_details(self, html: str, source_url: str) -> dict[str, Any]:
        products = self.extract_product_list(html, source_url)
        return products[0] if products else {"unresolved_fields": ["product"]}

    def extract_seller_information(self, html: str, source_url: str) -> dict[str, str]:
        nodes = parse_html_nodes(html)
        name = find_first_by_class(nodes, "seller-name") or "unresolved"
        domain = find_first_by_class(nodes, "seller-domain") or self.target_domain
        return {"seller_name": name, "seller_domain": domain, "source_url": source_url}

    def extract_contact_information(self, html: str, source_url: str) -> dict[str, str]:
        nodes = parse_html_nodes(html)
        email = find_first_by_class(nodes, "contact-email") or "unresolved"
        phone = find_first_by_class(nodes, "contact-phone") or "unresolved"
        return {"email": email, "phone": phone, "source_url": source_url}
