"""Generate cryptographically secure random secrets for CyberTrace AI .env setup.

Usage:
    python scripts/generate_secrets.py
"""

from __future__ import annotations

import secrets


def main() -> None:
    print("# Generated CSPRNG secrets (paste into your local .env, NEVER commit):")
    print(f"JWT_SECRET_KEY={secrets.token_urlsafe(48)}")
    print(f"POSTGRES_PASSWORD={secrets.token_urlsafe(24)}")


if __name__ == "__main__":
    main()
