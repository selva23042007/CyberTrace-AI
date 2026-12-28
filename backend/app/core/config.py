"""Centralized, environment-driven configuration using Pydantic Settings."""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed application settings loaded strictly from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = Field(default="CyberTrace AI", max_length=100)
    app_version: str = Field(default="0.1.0", max_length=32)
    app_env: Literal["development", "testing", "staging", "production"] = "development"
    app_debug: bool = False
    api_v1_prefix: str = "/api/v1"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_format: Literal["json", "text"] = "json"

    # Security & JWT
    jwt_secret_key: str = Field(
        ...,
        min_length=32,
        description="CSPRNG secret for signing JWTs. Must be >= 32 characters.",
    )
    jwt_algorithm: Literal["HS256", "HS384", "HS512"] = "HS256"
    jwt_issuer: str = "cybertrace-ai"
    jwt_audience: str = "cybertrace-ai-api"
    jwt_access_token_expire_minutes: int = Field(default=15, ge=5, le=120)
    jwt_refresh_token_expire_days: int = Field(default=7, ge=1, le=30)

    # Refresh & CSRF cookie settings
    auth_cookie_secure: bool = False
    auth_cookie_samesite: Literal["lax", "strict", "none"] = "lax"
    auth_cookie_domain: str | None = None
    refresh_cookie_name: str = "cybertrace_refresh"
    csrf_cookie_name: str = "cybertrace_csrf"
    csrf_header_name: str = "X-CSRF-Token"

    # Password reset settings
    password_reset_token_expire_minutes: int = Field(default=30, ge=5, le=120)
    email_provider: Literal["none", "dev_capture", "smtp"] = "none"
    email_from_address: str = "noreply@cybertrace.local"

    # Account lockout & MFA settings
    auth_lockout_max_failures: int = Field(default=5, ge=3, le=20)
    auth_lockout_window_minutes: int = Field(default=15, ge=1, le=120)
    mfa_issuer: str = "CyberTrace AI"
    mfa_rate_limit_max_attempts: int = Field(default=5, ge=1, le=50)
    mfa_rate_limit_window_seconds: int = Field(default=60, ge=10, le=600)

    # Rate limiting (single-process memory default; use Redis in multi-replica deployments)
    rate_limit_enabled: bool = True
    rate_limit_backend: Literal["memory", "redis"] = "memory"
    rate_limit_login_max_attempts: int = Field(default=10, ge=1, le=200)
    rate_limit_login_window_seconds: int = Field(default=60, ge=10, le=3600)
    rate_limit_refresh_max_attempts: int = Field(default=30, ge=1, le=500)
    rate_limit_reset_max_attempts: int = Field(default=5, ge=1, le=100)
    rate_limit_admin_max_attempts: int = Field(default=60, ge=1, le=1000)

    # Request size limit (bytes)
    max_request_body_bytes: int = Field(default=2_097_152, ge=1024, le=52_428_800)

    # Argon2id parameters (OWASP baseline)
    argon2_time_cost: int = Field(default=2, ge=1, le=10)
    argon2_memory_cost_kib: int = Field(default=65536, ge=8192, le=524288)
    argon2_parallelism: int = Field(default=1, ge=1, le=8)

    # CORS & Host restrictions
    cors_allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    trusted_hosts: str = "localhost,127.0.0.1,testserver"

    # Database (PostgreSQL primary engine)
    database_url: str = Field(
        default="postgresql+psycopg://cybertrace_app:changeme@localhost:5432/cybertrace",
    )
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_max_overflow: int = Field(default=20, ge=0, le=100)
    db_echo: bool = False

    # OpenRouter LLM provider (strictly free NVIDIA Nemotron 3.5 Super VL variant)
    llm_provider: Literal["none", "openrouter"] = "openrouter"
    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_model: str = "nvidia/nemotron-3.5-super-vl:free"
    llm_model: str = ""
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_timeout_seconds: int = Field(default=30, ge=5, le=300)
    llm_max_tokens: int = Field(default=1024, ge=64, le=16384)
    llm_temperature: float = Field(default=0.1, ge=0.0, le=2.0)

    # Authorized platform connector: Telegram Bot API only
    connectors_enabled: bool = False
    connectors_require_sandbox_mode: bool = True
    telegram_bot_token: str = ""
    telegram_webhook_secret: str = ""
    telegram_allowed_chat_ids: str = ""

    # Evidence integrity & upload security
    evidence_hash_algorithm: Literal["sha256"] = "sha256"
    evidence_storage_dir: str = "./evidence_store"
    evidence_max_file_size_bytes: int = Field(default=10_485_760, ge=1024, le=104_857_600)
    evidence_storage_backend: Literal["local", "postgres", "s3"] = "local"
    evidence_storage_quota_bytes: int = Field(default=262_144_000, ge=1024, le=10_737_418_240)

    @field_validator("cors_allowed_origins")
    @classmethod
    def reject_wildcard_cors(cls, value: str) -> str:
        origins = [o.strip() for o in value.split(",") if o.strip()]
        if "*" in origins:
            raise ValueError("Wildcard '*' is forbidden in CORS_ALLOWED_ORIGINS.")
        return value

    @model_validator(mode="after")
    def validate_production_constraints(self) -> Settings:
        if self.app_env in {"staging", "production"}:
            if self.app_debug:
                raise ValueError("APP_DEBUG must be false in staging/production.")
            if "REPLACE_WITH" in self.jwt_secret_key.upper():
                raise ValueError("JWT_SECRET_KEY still contains a placeholder value.")
            if self.database_url.startswith("sqlite"):
                raise ValueError("SQLite is not allowed in staging/production; use PostgreSQL.")
            if not self.connectors_require_sandbox_mode:
                raise ValueError("CONNECTORS_REQUIRE_SANDBOX_MODE must remain true.")
            if not self.auth_cookie_secure:
                raise ValueError("AUTH_COOKIE_SECURE must be true in staging/production.")
            if self.email_provider == "dev_capture":
                raise ValueError("EMAIL_PROVIDER=dev_capture is forbidden in staging/production.")
            if self.llm_provider == "openrouter" and (
                self.openrouter_model != "nvidia/nemotron-3.5-super-vl:free"
                or not self.openrouter_model.endswith(":free")
            ):
                raise ValueError(
                    "Production OpenRouter model must remain pinned to "
                    "'nvidia/nemotron-3.5-super-vl:free'."
                )
        return self

    @property
    def cors_origins_list(self) -> list[str]:
        return [o.strip() for o in self.cors_allowed_origins.split(",") if o.strip()]

    @property
    def trusted_hosts_list(self) -> list[str]:
        return [h.strip() for h in self.trusted_hosts.split(",") if h.strip()]

    @property
    def is_llm_configured(self) -> bool:
        if self.llm_provider == "openrouter":
            return bool(self.openrouter_api_key and self.openrouter_model)
        return False


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
