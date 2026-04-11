"""
Application Configuration - Single Source of Truth for All Settings

Loads all settings from environment variables using Pydantic BaseSettings v2.
Includes: Supabase credentials, Upstash Redis, Google Gemini AI, Cloudflare R2,
security keys, Sentry DSN, Render-specific settings, and operational toggles.

NEVER hardcode secrets here — all values from environment or .env file.

Usage:
    from app.core.config import settings
    db_url = settings.async_database_url
    is_prod = settings.is_production
"""

from __future__ import annotations

from typing import Optional

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """
    Central configuration loaded from environment variables.

    Pydantic Settings v2 automatically reads from:
    1. .env file (for local development)
    2. System environment variables (for production on Render)

    All fields have descriptive names, type hints, and defaults where safe.
    Critical secrets have no defaults — app crashes if missing.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ------------------------------------------------------------------
    # Application
    # ------------------------------------------------------------------
    APP_NAME: str = Field(default="acadionai-backend", description="Application identifier")
    APP_ENV: str = Field(default="development", description="Environment: development | staging | production")
    APP_DEBUG: bool = Field(default=False, description="Enable debug mode (NEVER true in production)")
    APP_VERSION: str = Field(default="1.0.0", description="Semantic version of the application")
    LOG_LEVEL: str = Field(default="INFO", description="Root log level: DEBUG | INFO | WARNING | ERROR")
    ALLOWED_ORIGINS: str = Field(
        default="http://localhost:3000",
        description="Comma-separated CORS allowed origins",
    )

    # ------------------------------------------------------------------
    # Supabase (PostgreSQL + Auth)
    # ------------------------------------------------------------------
    SUPABASE_URL: str = Field(..., description="Supabase project URL (e.g. https://xxx.supabase.co)")
    SUPABASE_ANON_KEY: str = Field(..., description="Supabase anon/public key (safe for frontend)")
    SUPABASE_SERVICE_ROLE_KEY: str = Field(..., description="Supabase service role key (backend only, bypasses RLS)")
    SUPABASE_JWT_SECRET: str = Field(..., description="JWT secret from Supabase dashboard → Settings → API")
    DATABASE_URL: str = Field(
        ...,
        description="Async connection string: postgresql+asyncpg://... (Transaction pooler, port 6543)",
    )
    DATABASE_URL_MIGRATION: Optional[str] = Field(
        default=None,
        description="Sync connection string for Alembic migrations (Session pooler, port 5432)",
    )

    # ------------------------------------------------------------------
    # Database Connection Pool
    # ------------------------------------------------------------------
    DB_POOL_SIZE: int = Field(default=20, description="Persistent connections in the pool")
    DB_MAX_OVERFLOW: int = Field(default=30, description="Extra temporary connections under load")
    DB_POOL_TIMEOUT: int = Field(default=60, description="Seconds to wait for a free connection")
    DB_POOL_RECYCLE: int = Field(default=1800, description="Recycle connections every N seconds (30 min)")

    # ------------------------------------------------------------------
    # Upstash Redis
    # ------------------------------------------------------------------
    REDIS_URL: str = Field(..., description="Redis connection URL (rediss://...)")
    REDIS_MAX_CONNECTIONS: int = Field(default=10, description="Max connections in Redis pool")
    REDIS_SOCKET_TIMEOUT: int = Field(default=5, description="Socket timeout in seconds")

    # ------------------------------------------------------------------
    # Google Gemini AI
    # ------------------------------------------------------------------
    GEMINI_API_KEY: str = Field(..., description="Google AI Studio API key for Gemini")
    GEMINI_PRIMARY_MODEL: str = Field(
        default="gemini-2.0-flash-exp",
        description="Primary model identifier",
    )
    GEMINI_FALLBACK_MODEL: str = Field(
        default="gemini-1.5-pro",
        description="Fallback model for complex tasks",
    )
    GEMINI_MAX_RETRIES: int = Field(default=3, description="Max retry attempts for Gemini API calls")
    GEMINI_TIMEOUT: int = Field(default=60, description="Request timeout in seconds for Gemini API")

    # ------------------------------------------------------------------
    # Cloudflare R2 (S3-compatible)
    # ------------------------------------------------------------------
    R2_ACCOUNT_ID: str = Field(default="", description="Cloudflare account ID")
    R2_ACCESS_KEY_ID: str = Field(default="", description="S3-compatible access key ID")
    R2_SECRET_ACCESS_KEY: str = Field(default="", description="S3-compatible secret access key")
    R2_BUCKET_NAME: str = Field(default="acadionai-files", description="R2 bucket name")
    R2_ENDPOINT_URL: str = Field(default="", description="R2 S3-compatible endpoint URL")
    R2_PUBLIC_URL: Optional[str] = Field(default=None, description="Public CDN URL for serving files")

    # ------------------------------------------------------------------
    # Security Keys
    # ------------------------------------------------------------------
    ENCRYPTION_KEY: str = Field(
        ...,
        description="Fernet key for PII encryption. Generate: python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'",
    )
    HMAC_SIGNING_SECRET: str = Field(
        ...,
        description="HMAC secret for request signing (≥32 chars, random)",
    )

    # ------------------------------------------------------------------
    # HTTP Client
    # ------------------------------------------------------------------
    HTTP_TIMEOUT_SECONDS: int = Field(default=30, description="Default timeout for external HTTP requests")
    HTTP_MAX_CONNECTIONS: int = Field(default=100, description="Max concurrent HTTP connections")
    HTTP_CONNECTION_POOL_SIZE: int = Field(default=20, description="HTTP connection pool size")
    HTTP_MAX_RETRIES: int = Field(default=3, description="Max retry attempts for external HTTP requests")

    # ------------------------------------------------------------------
    # Rate Limiting & Quotas
    # ------------------------------------------------------------------
    RATE_LIMIT_REQUESTS_PER_MINUTE: int = Field(default=60, description="Max API requests per minute per school")
    RATE_LIMIT_AI_REQUESTS_PER_MINUTE: int = Field(default=10, description="Max AI requests per minute per school")
    RATE_LIMIT_AUTH_REQUESTS_PER_MINUTE: int = Field(default=5, description="Max auth requests per minute per IP")

    # ------------------------------------------------------------------
    # Circuit Breaker
    # ------------------------------------------------------------------
    CIRCUIT_BREAKER_THRESHOLD_USD: float = Field(
        default=50.0,
        description="Emergency shutdown if this USD amount is spent within the window",
    )
    CIRCUIT_BREAKER_WINDOW_SECONDS: int = Field(default=300, description="Rolling window for spend monitoring (5 min)")
    CIRCUIT_BREAKER_RECOVERY_SECONDS: int = Field(default=600, description="Auto-recovery delay after trip (10 min)")

    # ------------------------------------------------------------------
    # AI Quota Defaults
    # ------------------------------------------------------------------
    AI_COST_SAFETY_MARGIN: float = Field(default=0.20, description="20% buffer on cost estimates")
    DEFAULT_AI_CREDITS_MONTHLY: int = Field(default=1000, description="Free-tier monthly AI credit allocation")
    DEFAULT_MONTHLY_LIMIT_USD: float = Field(default=100.0, description="Default max AI spend per school per month")

    # ------------------------------------------------------------------
    # Key Rotation
    # ------------------------------------------------------------------
    KEY_ROTATION_INTERVAL_DAYS: int = Field(default=90, description="Days between encryption key rotations")
    KEY_ROTATION_OVERLAP_HOURS: int = Field(default=24, description="Hours to keep old key valid during rotation")

    # ------------------------------------------------------------------
    # Sentry Error Tracking (optional in development)
    # ------------------------------------------------------------------
    SENTRY_DSN: Optional[str] = Field(default=None, description="Sentry project DSN. Omit to disable.")
    SENTRY_TRACES_SAMPLE_RATE: float = Field(
        default=0.1,
        description="Fraction of transactions to trace (0.0 – 1.0)",
    )

    # ------------------------------------------------------------------
    # SMS Gateway
    # ------------------------------------------------------------------
    SMS_PROVIDER: str = Field(
        default="msg91",
        description="SMS provider: msg91 | fast2sms | twilio",
    )
    MSG91_API_KEY: str = Field(default="", description="MSG91 API key from dashboard")
    MSG91_SENDER_ID: str = Field(default="", description="6-char DLT registered sender ID")
    MSG91_TEMPLATE_ID: str = Field(default="", description="DLT registered OTP template ID")
    SMS_OTP_EXPIRY_MINUTES: int = Field(default=10, description="OTP validity window in minutes")
    SMS_MAX_ATTEMPTS_PER_HOUR: int = Field(default=3, description="Max OTP requests per phone per hour")
    SMS_MAX_PER_SCHOOL_PER_DAY: int = Field(default=50, description="Max OTP SMS per school per day")
    SMS_DAILY_BUDGET_CAP: int = Field(default=500, description="Max SMS globally per day across all schools")

    # ------------------------------------------------------------------
    # Bulk Import
    # ------------------------------------------------------------------
    BULK_IMPORT_BATCH_SIZE: int = Field(default=10, description="Records per batch in bulk import")
    BULK_IMPORT_RATE_LIMIT_SECONDS: int = Field(default=2, description="Delay between bulk import batches (seconds)")

    # ------------------------------------------------------------------
    # Platform / Render
    # ------------------------------------------------------------------
    RENDER_EXTERNAL_URL: Optional[str] = Field(default=None, description="Public URL assigned by Render")
    PORT: int = Field(default=8000, description="Server port (Render sets this automatically)")

    FCM_PROJECT_ID: str = Field(default="", description="Firebase project ID")
    FCM_CREDENTIALS_PATH: str = Field(default="", description="Path to Firebase service account JSON")

    ENABLE_NOTIFICATIONS: bool = Field(
        default=True,
        description="When False, push notification sends are skipped (FCM not invoked)",
    )
    # ==================== Validators ====================

    @field_validator("APP_ENV")
    @classmethod
    def validate_app_env(cls, v: str) -> str:
        allowed = {"development", "staging", "production"}
        if v not in allowed:
            raise ValueError(f"APP_ENV must be one of {allowed}, got '{v}'")
        return v

    @field_validator("LOG_LEVEL")
    @classmethod
    def validate_log_level(cls, v: str) -> str:
        allowed = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        v_upper = v.upper()
        if v_upper not in allowed:
            raise ValueError(f"LOG_LEVEL must be one of {allowed}, got '{v}'")
        return v_upper

    @field_validator("SENTRY_TRACES_SAMPLE_RATE")
    @classmethod
    def validate_sample_rate(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("SENTRY_TRACES_SAMPLE_RATE must be between 0.0 and 1.0")
        return v

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        """Enforce strict rules when running in production."""
        if self.APP_ENV == "production":
            if self.APP_DEBUG:
                raise ValueError("APP_DEBUG must be False in production")
            if not self.SENTRY_DSN:
                import warnings
                warnings.warn("SENTRY_DSN is not set in production — error tracking disabled", stacklevel=2)
        return self

    # ==================== Computed Properties ====================

    @property
    def is_production(self) -> bool:
        """True when running in production environment."""
        return self.APP_ENV == "production"

    @property
    def is_development(self) -> bool:
        """True when running in local development."""
        return self.APP_ENV == "development"

    @property
    def async_database_url(self) -> str:
        """
        Returns the DATABASE_URL ensuring the asyncpg driver prefix.
        Adds SSL require for production Supabase connections.
        """
        url = self.DATABASE_URL
        if not url.startswith("postgresql+asyncpg://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        return url

    @property
    def sync_database_url(self) -> str:
        """
        Returns a synchronous database URL (for Alembic migrations).
        Falls back to DATABASE_URL with psycopg2 driver.
        """
        if self.DATABASE_URL_MIGRATION:
            url = self.DATABASE_URL_MIGRATION
        else:
            url = self.DATABASE_URL
        # Ensure synchronous driver
        url = url.replace("postgresql+asyncpg://", "postgresql://", 1)
        return url

    @property
    def r2_endpoint(self) -> str:
        """Computed R2 S3-compatible endpoint from account ID if not set explicitly."""
        if self.R2_ENDPOINT_URL:
            return self.R2_ENDPOINT_URL
        return f"https://{self.R2_ACCOUNT_ID}.r2.cloudflarestorage.com"

    
    @property
    def cors_origins(self) -> list[str]:
        """Parse comma-separated ALLOWED_ORIGINS into a list."""
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]

    def validate_critical_secrets(self) -> None:
        """
        Validate that all critical secrets are present and well-formed.
        Call during startup — fails fast with actionable error messages.
        """
        errors: list[str] = []

        if not self.SUPABASE_URL.startswith("https://"):
            errors.append("SUPABASE_URL must start with https://")

        if len(self.SUPABASE_JWT_SECRET) < 32:
            errors.append("SUPABASE_JWT_SECRET must be ≥ 32 characters")

        if len(self.HMAC_SIGNING_SECRET) < 32:
            errors.append("HMAC_SIGNING_SECRET must be ≥ 32 characters")

        if not self.DATABASE_URL:
            errors.append("DATABASE_URL is required")

        if not self.REDIS_URL:
            errors.append("REDIS_URL is required")

        if not self.GEMINI_API_KEY:
            errors.append("GEMINI_API_KEY is required")

        if not self.ENCRYPTION_KEY:
            errors.append("ENCRYPTION_KEY is required")
        else:
            # Validate Fernet key format (44-character base64 string)
            try:
                import base64
                decoded = base64.urlsafe_b64decode(self.ENCRYPTION_KEY.encode())
                if len(decoded) != 32:
                    errors.append("ENCRYPTION_KEY must be a valid 32-byte Fernet key (base64-encoded)")
            except Exception:
                errors.append("ENCRYPTION_KEY must be a valid base64-encoded Fernet key")

        if self.R2_ACCOUNT_ID and not self.R2_ACCESS_KEY_ID:
            errors.append("R2_ACCESS_KEY_ID is required when R2_ACCOUNT_ID is set")
        if self.R2_ACCOUNT_ID and not self.R2_SECRET_ACCESS_KEY:
            errors.append("R2_SECRET_ACCESS_KEY is required when R2_ACCOUNT_ID is set")

        if errors:
            raise ValueError(
                "Configuration validation failed:\n  • " + "\n  • ".join(errors)
            )

    def is_feature_enabled(self, feature_key: str) -> bool:
        key = (feature_key or "").strip().lower().replace("-", "_")
        if not key:
            return False
        attr = f"ENABLE_{key.upper()}"
        if hasattr(self, attr):
            return bool(getattr(self, attr))
        return False


# ------------------------------------------------------------------
# Singleton — import `settings` everywhere
# ------------------------------------------------------------------
settings = Settings()  # type: ignore[call-arg]

