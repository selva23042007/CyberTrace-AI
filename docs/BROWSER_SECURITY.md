# Browser & SSRF Security

`backend/app/security/ssrf.py` enforces strict allowlist navigation before any Playwright navigation or session creation:
- Blocks non-`http`/`https` schemes (`file://`, `javascript:`, `data:`).
- Blocks `localhost`, `.localhost`, `127.0.0.0/8`, `::1`, private RFC 1918 ranges, link-local / cloud metadata (`169.254.169.254`, `metadata.google.internal`).
- Rejects any domain outside the approved synthetic test-domain allowlist.
- Revalidates DNS resolution and post-redirect URLs.
