"""Centralized registry of authorized synthetic website adapters."""

from __future__ import annotations

from app.websites.adapter_a import EcommerceAdapterA
from app.websites.adapter_b import EcommerceAdapterB
from app.websites.base import WebsiteAdapter


class WebsiteAdapterRegistry:
    def __init__(self) -> None:
        self._adapters: dict[str, WebsiteAdapter] = {}

    def register(self, adapter: WebsiteAdapter) -> None:
        self._adapters[adapter.adapter_id] = adapter

    def get(self, adapter_id: str) -> WebsiteAdapter | None:
        return self._adapters.get(adapter_id)

    def list_adapters(self) -> list[WebsiteAdapter]:
        return list(self._adapters.values())


_registry: WebsiteAdapterRegistry | None = None


def get_website_adapter_registry() -> WebsiteAdapterRegistry:
    global _registry
    if _registry is None:
        reg = WebsiteAdapterRegistry()
        reg.register(EcommerceAdapterA())
        reg.register(EcommerceAdapterB())
        _registry = reg
    return _registry
