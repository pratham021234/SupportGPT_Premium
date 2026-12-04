"""Validated environment configuration for the SupportGPT backend."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from typing import Any, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Find the repository-level .env during local development. In the Docker image,
# apps/api is copied to /app, so the repository root is /app and may have no
# .env file; keep the fallback inside the API application root.
_CONFIG_PATH = Path(__file__).resolve()
_ROOT_ENV_PATH = next(
    (parent / ".env" for parent in _CONFIG_PATH.parents if (parent / ".env").is_file()),
    _CONFIG_PATH.parents[2] / ".env",
)

EnvironmentName = Literal["development", "test", "staging", "production"]
SameSitePolicy = Literal["lax", "strict", "none"]
EmailProviderName = Literal["smtp", "resend"]

_INSECURE_SECRET_MARKERS = (
    "dev-only",
    "change-me",
    "changeme",
    "insecure",
    "example",
    "placeholder",
)


def _parse_string_list(value: Any) -> list[str]:
    """Parse JSON arrays or comma-separated environment list values."""
    if value is None or value == "":
        return []
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        raw = value.strip()
        if raw.startswith("["):
            parsed = json.loads(raw)
            if not isinstance(parsed, list):
                raise ValueError("Expected a JSON list for list setting.")
            return [str(item).strip() for item in parsed if str(item).strip()]
        return [item.strip() for item in raw.split(",") if item.strip()]
    raise ValueError(f"Unsupported list format: {type(value).__name__}")


class Settings(BaseSettings):
    """Strongly-typed application settings."""

    model_config = SettingsConfigDict(
        env_file=(".env", str(_ROOT_ENV_PATH)),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # Application
    APP_NAME: str = "SupportGPT"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: EnvironmentName = "development"
    DEBUG: bool = False
    LOG_LEVEL: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    LOG_JSON: bool = False

    # HTTP / API
    API_HOST: str = "0.0.0.0"
    API_PORT: int = Field(default=8000, ge=1, le=65535)
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    TRUSTED_ORIGINS: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://127.0.0.1:3000"]
    )
    TRUSTED_HOSTS: list[str] = Field(default_factory=lambda: ["localhost", "127.0.0.1"])
    FRONTEND_PUBLIC_URL: str = "http://localhost:3000"

    # Security baseline & authentication sessions
    SECRET_KEY: SecretStr = SecretStr("dev-only-insecure-secret-key-change-before-staging")
    SESSION_COOKIE_NAME: str = "supportgpt_session"
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SECURE: bool = False
    SESSION_COOKIE_SAMESITE: SameSitePolicy = "lax"
    ACCESS_COOKIE_NAME: str = "supportgpt_access"
    REFRESH_COOKIE_NAME: str = "supportgpt_refresh"
    CSRF_COOKIE_NAME: str = "supportgpt_csrf"
    CSRF_HEADER_NAME: str = "X-CSRF-Token"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=15, ge=5, le=120)
    REFRESH_SESSION_EXPIRE_DAYS: int = Field(default=7, ge=1, le=90)
    REMEMBER_ME_EXPIRE_DAYS: int = Field(default=30, ge=1, le=180)
    EMAIL_VERIFICATION_EXPIRE_HOURS: int = Field(default=24, ge=1, le=168)
    PASSWORD_RESET_EXPIRE_MINUTES: int = Field(default=30, ge=5, le=240)
    INVITATION_EXPIRE_HOURS: int = Field(default=72, ge=1, le=336)
    KNOWLEDGE_STORAGE_DIR: str = ""
    KNOWLEDGE_MAX_FILE_SIZE_BYTES: int = Field(default=10_485_760, ge=1024, le=52_428_800)
    RATE_LIMIT_ALLOW_IN_MEMORY_FALLBACK: bool | None = None
    LOGIN_RATE_LIMIT_MAX_ATTEMPTS: int = Field(default=5, ge=1, le=50)
    LOGIN_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=900, ge=30, le=86400)
    REGISTER_RATE_LIMIT_MAX_REQUESTS: int = Field(default=5, ge=1, le=50)
    REGISTER_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=600, ge=30, le=86400)
    RESEND_VERIFICATION_RATE_LIMIT_MAX_REQUESTS: int = Field(default=3, ge=1, le=20)
    RESEND_VERIFICATION_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=600, ge=30, le=86400)
    PASSWORD_RESET_RATE_LIMIT_MAX_REQUESTS: int = Field(default=5, ge=1, le=50)
    PASSWORD_RESET_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=900, ge=30, le=86400)
    WIDGET_SESSION_EXPIRE_HOURS: int = Field(default=168, ge=1, le=720)
    WIDGET_SESSION_RATE_LIMIT_MAX_REQUESTS: int = Field(default=20, ge=1, le=500)
    WIDGET_SESSION_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=300, ge=10, le=86400)
    WIDGET_MESSAGE_RATE_LIMIT_MAX_REQUESTS: int = Field(default=30, ge=1, le=500)
    WIDGET_MESSAGE_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=60, ge=10, le=86400)

    # PostgreSQL
    DATABASE_URL: str = (
        "postgresql+asyncpg://supportgpt:supportgpt_dev_password@localhost:5432/supportgpt"
    )

    @field_validator("DATABASE_URL", mode="before")
    @classmethod
    def _normalize_async_database_url(cls, value: Any) -> Any:
        """Translate libpq sslmode query parameters to asyncpg's ssl parameter."""
        if not isinstance(value, str) or not value:
            return value
        parts = urlsplit(value)
        query = parse_qsl(parts.query, keep_blank_values=True)
        # asyncpg does not implement libpq's channel_binding option.
        # Neon/libpq URLs commonly include it, so discard it for asyncpg.
        normalized_query = [
            ("ssl" if key == "sslmode" else key, val)
            for key, val in query
            if key != "channel_binding"
        ]
        return urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(normalized_query), parts.fragment)
        )
    DATABASE_URL_SYNC: str = (
        "postgresql+psycopg://supportgpt:supportgpt_dev_password@localhost:5432/supportgpt"
    )
    DATABASE_POOL_SIZE: int = Field(default=10, ge=1, le=100)
    DATABASE_MAX_OVERFLOW: int = Field(default=20, ge=0, le=100)
    HEALTHCHECK_TIMEOUT_SECONDS: float = Field(default=1.5, gt=0.1, le=10.0)

    # Redis & Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"

    # Qdrant
    QDRANT_URL: str = "http://localhost:6333"
    QDRANT_API_KEY: SecretStr | None = None
    QDRANT_COLLECTION_PREFIX: str = "supportgpt"

    # AI Integration Boundaries (configured lazily; never called during startup)
    AI_DEFAULT_PROVIDER: str = "gemini"
    AI_FALLBACK_PROVIDERS: list[str] = Field(default_factory=lambda: ["gemini"])
    AI_REQUEST_TIMEOUT_SECONDS: float = Field(default=30.0, gt=1.0, le=300.0)
    GEMINI_API_KEY: SecretStr | None = None
    OPENAI_API_KEY: SecretStr | None = None
    ANTHROPIC_API_KEY: SecretStr | None = None
    EMBEDDING_PROVIDER: str = "gemini"
    EMBEDDING_MODEL: str = "gemini-embedding-001"
    EMBEDDING_DIMENSIONS: int = Field(default=768, ge=64, le=4096)
    KNOWLEDGE_CHUNK_SIZE: int = Field(default=900, ge=100, le=8000)
    KNOWLEDGE_CHUNK_OVERLAP: int = Field(default=120, ge=0, le=2000)
    KNOWLEDGE_URL_FETCH_TIMEOUT_SECONDS: float = Field(default=10.0, gt=1.0, le=60.0)
    KNOWLEDGE_URL_MAX_BYTES: int = Field(default=2_097_152, ge=1024, le=10_485_760)

    # Contact & Optional Outbound Email
    CONTACT_NOTIFICATION_EMAIL: str | None = None
    EMAIL_PROVIDER: EmailProviderName = "smtp"
    EMAIL_HTTP_TIMEOUT_SECONDS: float = Field(default=10.0, gt=0.5, le=60.0)
    RESEND_API_KEY: SecretStr | None = None
    RESEND_FROM_EMAIL: str | None = None
    SMTP_HOST: str | None = None
    SMTP_PORT: int = Field(default=587, ge=1, le=65535)
    SMTP_USER: str | None = None
    SMTP_PASSWORD: SecretStr | None = None
    SMTP_USE_TLS: bool = True
    SMTP_FROM_EMAIL: str | None = None
    SMTP_FROM_NAME: str = "SupportGPT"
    SMTP_TIMEOUT_SECONDS: float = Field(default=10.0, gt=0.5, le=60.0)
    DEV_AUTH_OUTBOX_ENABLED: bool = False
    CONTACT_RATE_LIMIT_MAX_REQUESTS: int = Field(default=5, ge=1, le=100)
    CONTACT_RATE_LIMIT_WINDOW_SECONDS: int = Field(default=600, ge=10, le=86400)
    CONTACT_DUPLICATE_WINDOW_SECONDS: int = Field(default=600, ge=10, le=86400)

    @field_validator(
        "CORS_ORIGINS",
        "TRUSTED_ORIGINS",
        "TRUSTED_HOSTS",
        "AI_FALLBACK_PROVIDERS",
        mode="before",
    )
    @classmethod
    def _validate_list_settings(cls, value: Any) -> list[str]:
        return _parse_string_list(value)

    @field_validator("EMAIL_PROVIDER", mode="before")
    @classmethod
    def _normalize_email_provider(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().lower()
        return value

    @field_validator("API_V1_PREFIX")
    @classmethod
    def _validate_api_prefix(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized.startswith("/"):
            raise ValueError("API_V1_PREFIX must start with '/'.")
        return normalized.rstrip("/") or "/api/v1"

    @model_validator(mode="after")
    def _enforce_environment_security(self) -> Settings:
        if self.ENVIRONMENT != "development" and self.DEV_AUTH_OUTBOX_ENABLED:
            raise ValueError("DEV_AUTH_OUTBOX_ENABLED is strictly allowed in development only.")

        if self.ENVIRONMENT in ("staging", "production"):
            secret_val = self.SECRET_KEY.get_secret_value()
            if len(secret_val) < 32 or any(
                marker in secret_val.lower() for marker in _INSECURE_SECRET_MARKERS
            ):
                raise ValueError(
                    "SECRET_KEY must be a strong, non-placeholder secret (>=32 chars) "
                    f"in {self.ENVIRONMENT}."
                )
            if "*" in self.CORS_ORIGINS or "*" in self.TRUSTED_ORIGINS:
                raise ValueError(
                    f"Wildcard '*' in CORS_ORIGINS / TRUSTED_ORIGINS is forbidden in "
                    f"{self.ENVIRONMENT}."
                )
            if self.ENVIRONMENT == "production":
                if self.DEBUG:
                    raise ValueError("DEBUG must be false in production.")
                if not self.SESSION_COOKIE_SECURE:
                    raise ValueError("SESSION_COOKIE_SECURE must be true in production.")
        return self

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT == "production"

    @property
    def is_smtp_configured(self) -> bool:
        return bool(
            self.SMTP_HOST
            and self.SMTP_HOST.strip()
            and self.SMTP_FROM_EMAIL
            and self.SMTP_FROM_EMAIL.strip()
        )

    @property
    def is_resend_configured(self) -> bool:
        api_key = self.RESEND_API_KEY.get_secret_value().strip() if self.RESEND_API_KEY else ""
        from_email = self.RESEND_FROM_EMAIL.strip() if self.RESEND_FROM_EMAIL else ""
        return bool(api_key and from_email)

    @property
    def is_email_delivery_configured(self) -> bool:
        if self.EMAIL_PROVIDER == "resend":
            return self.is_resend_configured
        return self.is_smtp_configured

    @property
    def is_contact_email_configured(self) -> bool:
        return bool(
            self.is_email_delivery_configured
            and self.CONTACT_NOTIFICATION_EMAIL
            and self.CONTACT_NOTIFICATION_EMAIL.strip()
        )

    @property
    def allow_rate_limit_memory_fallback(self) -> bool:
        if self.is_production:
            return False
        if self.RATE_LIMIT_ALLOW_IN_MEMORY_FALLBACK is None:
            return True
        return self.RATE_LIMIT_ALLOW_IN_MEMORY_FALLBACK


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached validated Settings instance."""
    return Settings()
