"""
School Schemas — API Contracts for School (Tenant) Management

Defines the public API contract for creating, updating, and reading
school records.  Encrypted payment gateway fields and internal
configuration blobs are **never** exposed.

Schema inventory:
    - ``SchoolCreate``   — fields required to register a new school
    - ``SchoolUpdate``   — partially updatable school fields
    - ``SchoolResponse`` — full school representation for admin APIs
    - ``SchoolSummary``  — lightweight projection for lists / dropdowns
    - ``SuspendSchoolRequest`` — payload for the suspend action
"""

import datetime as dt
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

# ======================================================================
# Create
# ======================================================================

class SchoolCreate(BaseModel):
    """
    Payload for registering a new school.

    Only client-writable identity and contact fields are exposed.
    System-managed columns (``school_id``, timestamps, status flags,
    encrypted payment fields) are excluded.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    name: str = Field(
        ...,
        min_length=2,
        max_length=255,
        description="Official school name",
        examples=["Delhi Public School, R.K. Puram"],
    )
    logo_url: str | None = Field(
        default=None,
        max_length=2048,
        description="URL to the school logo in object storage",
    )

    # Address ----------------------------------------------------------
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country: str | None = Field(
        default="India",
        max_length=100,
    )

    # Contact ----------------------------------------------------------
    phone_number: str | None = Field(
        default=None,
        max_length=20,
        description="Contact phone number (E.164 recommended)",
    )
    email: EmailStr | None = Field(
        default=None,
        description="Administrative email address",
    )
    website: str | None = Field(
        default=None,
        max_length=2048,
        description="School website URL",
    )

    # Optional config --------------------------------------------------
    configuration: dict[str, Any] | None = Field(
        default=None,
        description="Arbitrary school-level configuration JSON",
    )

    # --- Validators ---------------------------------------------------
    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        if v is not None:
            cleaned = v.strip().replace(" ", "").replace("-", "")
            if not cleaned.startswith("+"):
                cleaned = f"+91{cleaned}"  # default to India
            if len(cleaned) < 10 or len(cleaned) > 15:
                msg = "Phone number must be 10–15 digits (including country code)"
                raise ValueError(msg)
        return v

    @field_validator("postal_code")
    @classmethod
    def validate_postal_code(cls, v: str | None) -> str | None:
        if v is not None and not v.strip():
            return None
        return v


# ======================================================================
# Update
# ======================================================================

class SchoolUpdate(BaseModel):
    """
    Partial-update payload for a school.

    Every field is optional.  Only supplied fields are persisted.
    System-managed and encrypted fields are excluded.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=255)
    logo_url: str | None = Field(default=None, max_length=2048)

    # Address
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    country: str | None = Field(default=None, max_length=100)

    # Contact
    phone_number: str | None = Field(default=None, max_length=20)
    email: EmailStr | None = None
    website: str | None = Field(default=None, max_length=2048)

    # Config
    configuration: dict[str, Any] | None = None

    # Status — only is_active can be toggled directly; suspension has
    # its own action endpoint.
    is_active: bool | None = None

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        if v is not None:
            cleaned = v.strip().replace(" ", "").replace("-", "")
            if not cleaned.startswith("+"):
                cleaned = f"+91{cleaned}"
            if len(cleaned) < 10 or len(cleaned) > 15:
                msg = "Phone number must be 10–15 digits (including country code)"
                raise ValueError(msg)
        return v


# ======================================================================
# Response
# ======================================================================

class SchoolResponse(BaseModel):
    """
    Full school representation returned by admin APIs.

    Excludes:
    - ``razorpay_key_id_encrypted``
    - ``razorpay_key_secret_encrypted``
    - ``razorpay_webhook_secret_encrypted``
    - ``configuration`` internal blob (selectively exposed in settings)
    """

    model_config = ConfigDict(from_attributes=True)

    school_id: int
    name: str
    logo_url: str | None = None

    # Address
    address: str | None = None
    city: str | None = None
    state: str | None = None
    postal_code: str | None = None
    country: str | None = None

    # Contact
    phone_number: str | None = None
    email: str | None = None
    website: str | None = None

    # Status
    is_active: bool | None = True

    # Timestamps
    created_at: dt.datetime | None = None
    updated_at: dt.datetime | None = None


# ======================================================================
# Summary (lightweight projection for lists / dropdowns)
# ======================================================================

class SchoolSummary(BaseModel):
    """Minimal school projection for lists, dropdowns, and references."""

    model_config = ConfigDict(from_attributes=True)

    school_id: int
    name: str
    logo_url: str | None = None
    city: str | None = None
    state: str | None = None
    is_active: bool


# ======================================================================
# Action schemas
# ======================================================================

class SuspendSchoolRequest(BaseModel):
    """Payload for the suspend-school action endpoint."""

    model_config = ConfigDict(extra="forbid")

    reason: str = Field(
        ...,
        min_length=5,
        max_length=1000,
        description="Human-readable reason for suspension",
    )


class PaymentConfigUpdate(BaseModel):
    """
    Payload for updating Razorpay payment gateway credentials.

    All fields are optional — only supplied fields are updated.
    Raw values are encrypted by the service before storage and are
    **never** returned in any API response.
    """

    model_config = ConfigDict(extra="forbid")

    razorpay_key_id: str | None = Field(
        default=None,
        min_length=10,
        max_length=255,
        description="Razorpay API Key ID (e.g. rzp_test_… or rzp_live_…)",
    )
    razorpay_key_secret: str | None = Field(
        default=None,
        min_length=10,
        max_length=255,
        description="Razorpay API Key Secret",
    )
    razorpay_webhook_secret: str | None = Field(
        default=None,
        min_length=10,
        max_length=255,
        description="Razorpay Webhook Secret (whsec_…)",
    )


# ======================================================================
# Dashboard / Onboarding / Activity
# ======================================================================

class DashboardKPIResponse(BaseModel):
    """KPI counters for the admin dashboard."""

    school_id: int
    name: str
    is_active: bool
    has_payment_configured: bool
    active_academic_year: str | None = None
    total_academic_years: int = 0
    total_profiles: int = 0


class OnboardingStatusResponse(BaseModel):
    """Onboarding milestone checklist."""

    school_profile_complete: bool = False
    academic_year_created: bool = False
    payment_configured: bool = False
    first_staff_added: bool = False


class PaymentConfigStatusResponse(BaseModel):
    """Which Razorpay credential fields are set."""

    has_key_id: bool = False
    has_key_secret: bool = False
    has_webhook_secret: bool = False


class ActivityFeedItem(BaseModel):
    """Single entry in the admin dashboard activity feed."""

    action_type: str
    table_name: str | None = None
    record_id: str | None = None
    user_id: str | None = None
    action_timestamp: str | None = None
