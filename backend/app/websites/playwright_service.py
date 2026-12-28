"""Open-source Playwright Chromium service with SSRF checks & bounded execution."""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from typing import Any

from app.core.exceptions import ServiceUnavailableError
from app.security.ssrf import validate_navigation_url


@dataclass(frozen=True)
class BrowserCaptureResult:
    url: str
    title: str
    html: str
    screenshot_png: bytes


class PlaywrightBrowserService:
    """Lazy-loading Playwright wrapper (no paid browser automation dependencies)."""

    def __init__(self, *, headless: bool = True, timeout_ms: int = 15_000) -> None:
        self._headless = headless
        self._timeout_ms = timeout_ms

    @staticmethod
    def is_available() -> bool:
        return importlib.util.find_spec("playwright") is not None

    def health(self) -> dict[str, Any]:
        installed = self.is_available()
        return {
            "engine": "playwright_chromium",
            "installed": installed,
            "headless": self._headless,
            "timeout_ms": self._timeout_ms,
            "status": "available" if installed else "playwright_not_installed",
            "install_hint": (
                None if installed else "pip install playwright && playwright install chromium"
            ),
        }

    async def fetch_and_capture(
        self,
        url: str,
        *,
        approved_domains: set[str] | frozenset[str],
        max_html_bytes: int = 1_048_576,
    ) -> BrowserCaptureResult:
        """Navigate to an allowlisted URL with SSRF revalidation on final URL."""
        safe_url = validate_navigation_url(url, approved_domains=approved_domains, check_dns=True)
        if not self.is_available():
            raise ServiceUnavailableError(
                "Playwright is not installed in this environment. "
                "Install with: pip install playwright && playwright install chromium"
            )

        from playwright.async_api import async_playwright  # type: ignore[import-not-found]

        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=self._headless)
            try:
                page = await browser.new_page()
                page.set_default_timeout(self._timeout_ms)
                await page.goto(safe_url, wait_until="domcontentloaded")
                # Revalidate final URL in case of HTTP/JS redirect.
                final_url = validate_navigation_url(
                    page.url, approved_domains=approved_domains, check_dns=True
                )
                title = await page.title()
                html = (await page.content())[:max_html_bytes]
                png = await page.screenshot(full_page=True)
                return BrowserCaptureResult(
                    url=final_url, title=title, html=html, screenshot_png=png
                )
            finally:
                await browser.close()
