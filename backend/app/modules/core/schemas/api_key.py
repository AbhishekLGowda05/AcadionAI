"""
Service API Key Schemas — Encrypted Key Vault API Contracts

Stores encrypted API keys for external services.  **No encrypted data
is ever exposed in any schema.**

Schema inventory:
    - ``ServiceAPIKeyCreate``   — payload to register a new API key
    - ``ServiceAPIKeyRotate``   — payload for key rotation
    - ``ServiceAPIKeyResponse`` — safe metadata-only representation
"""

import datetime as dt
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

# ======================================================================
# Allowed key types (matches DB CHECK constraint)
# ======================================================================

KEY_TYPES = (
    "openrouter",
    "openai",
    "anthropic",
    "razorpay",
    "sms_gateway",
    "whatsapp",
    "internal_agent",
    "hmac_signing",
)


# ======================================================================
# Create
# ======================================================================

class ServiceAPIKeyCreate(BaseModel):
    """
    Payload to register a new external API key.

    The raw key and secret are accepted here in plaintext — the
    **service layer** encrypts them before persisting.  They are
    **never** returned in any response schema.

    ``school_id`` comes from JWT for school-scoped keys, or is
    omitted (``None``) for platform-wide keys.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    key_name: str = Field(
        ...,
        min_length=2,
        max_length=100,
        description="Human-readable label for the key",
        examples=["OpenRouter Production Key"],
    )
    key_type: str = Field(
        ...,
        description="Service type for the key",
    )
    api_key: str = Field(
        ...,
        min_length=8,
        max_length=500,
        description="Raw API key (will be encrypted at rest)",
    )
    api_secret: str | None = Field(
        default=None,
        max_length=500,
        description="Raw API secret (will be encrypted at rest)",
    )
    webhook_secret: str | None = Field(
        default=None,
        max_length=500,
        description="Raw webhook signing secret (will be encrypted at rest)",
    )
    rotation_schedule_days: int = Field(
        default=90,
        ge=7,
        le=365,
        description="Auto-rotation interval in days",
    )

    @field_validator("key_type")
    @classmethod
    def validate_key_type(cls, v: str) -> str:
        v_lower = v.lower().strip()
        if v_lower not in KEY_TYPES:
            msg = f"key_type must be one of {KEY_TYPES}"
            raise ValueError(msg)
        return v_lower


# ======================================================================
# Rotate
# ======================================================================

class ServiceAPIKeyRotate(BaseModel):
    """
    Payload for rotating an existing API key.

    The new raw key/secret are accepted in plaintext and encrypted
    by the service layer.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    new_api_key: str = Field(
        ...,
        min_length=8,
        max_length=500,
        description="New raw API key (will be encrypted)",
    )
    new_api_secret: str | None = Field(
        default=None,
        max_length=500,
        description="New raw API secret (will be encrypted)",
    )


# ======================================================================
# Response (metadata only — NEVER expose encrypted payloads)
# ======================================================================

class ServiceAPIKeyResponse(BaseModel):
    """
    Safe, metadata-only representation of an API key.

    The following fields are **NEVER** exposed:
        - ``api_key_encrypted``
        - ``api_secret_encrypted``
        - ``webhook_secret_encrypted``
        - ``active_key``
        - ``previous_key``
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int | None = None
    key_name: str
    key_type: str
    is_active: bool
    last_rotated_at: dt.datetime
    rotation_schedule_days: int
    created_at: dt.datetime
    updated_at: dt.datetime
    created_by: UUID | None = None

    # Derived indicator (set by service layer)
    has_secret: bool = Field(
        default=False,
        description="Whether an API secret is configured (without revealing it)",
    )
    has_webhook_secret: bool = Field(
        default=False,
        description="Whether a webhook secret is configured",
    )
