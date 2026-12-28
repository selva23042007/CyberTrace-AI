"""SSRF protection & strict target-domain allowlisting for website automation."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

from app.core.exceptions import AppError

ALLOWED_SCHEMES: frozenset[str] = frozenset({"http", "https"})

# Default approved synthetic test domains (never real commercial websites).
DEFAULT_APPROVED_TEST_DOMAINS: frozenset[str] = frozenset(
    {
        "apexdemo-test.example.org",
        "novamart-test.example.org",
    }
)

_BLOCKED_HOSTNAMES: frozenset[str] = frozenset(
    {
        "localhost",
        "localhost.localdomain",
        "metadata.google.internal",
        "metadata.internal",
    }
)


def _is_disallowed_ip(addr: str) -> bool:
    ip = ipaddress.ip_address(addr)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_navigation_url(
    url: str,
    *,
    approved_domains: set[str] | frozenset[str] | None = None,
    check_dns: bool = False,
) -> str:
    """Validate URL scheme, host, IP range, and explicit domain allowlist.

    Raises AppError(code='SSRF_BLOCKED') for loopback, private IP, cloud metadata,
    non-HTTP(S) schemes, or unapproved domains.
    """
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise AppError(
            f"Disallowed URL scheme '{parsed.scheme or '(empty)'}'. Only http/https allowed.",
            code="SSRF_BLOCKED",
            status_code=400,
        )

    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise AppError("URL must include a valid hostname.", code="SSRF_BLOCKED", status_code=400)

    if host in _BLOCKED_HOSTNAMES or host.endswith(".localhost"):
        raise AppError(
            "Navigation to localhost or internal metadata hostnames is blocked.",
            code="SSRF_BLOCKED",
            status_code=400,
        )

    # Literal IP checks (IPv4/IPv6).
    try:
        if _is_disallowed_ip(host):
            raise AppError(
                "Navigation to private, loopback, or link-local IPs is blocked.",
                code="SSRF_BLOCKED",
                status_code=400,
            )
    except ValueError:
        # Host is a domain name, not an IP literal.
        pass

    domains = (
        approved_domains if approved_domains is not None else DEFAULT_APPROVED_TEST_DOMAINS
    )
    allowlist = {d.strip().lower() for d in domains if d.strip()}
    if host not in allowlist:
        raise AppError(
            f"Domain '{host}' is not in the approved synthetic test-domain allowlist.",
            code="SSRF_BLOCKED",
            status_code=400,
        )

    if check_dns:
        try:
            infos = socket.getaddrinfo(host, None)
        except socket.gaierror:
            return url.strip()
        for info in infos:
            resolved_ip = info[4][0]
            if _is_disallowed_ip(resolved_ip):
                raise AppError(
                    "DNS resolution pointed to a blocked private/loopback/link-local IP.",
                    code="SSRF_BLOCKED",
                    status_code=400,
                )

    return url.strip()
