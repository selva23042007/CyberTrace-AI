# Playwright Automation Engine

`backend/app/websites/playwright_service.py` wraps open-source **Playwright (Chromium)** with lazy import so the API starts cleanly even when Chromium is not yet installed.

Install when ready for live headless browser capture:
```bash
pip install playwright
playwright install chromium
```
Every navigation enforces explicit timeouts, bounded HTML capture size, and SSRF revalidation of the final URL after redirects.
