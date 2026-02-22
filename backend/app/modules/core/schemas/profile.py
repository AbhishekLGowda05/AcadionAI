"""
Profile Schemas — API Contracts for User Identity Management

The ``Profile`` table maps to Supabase ``auth.users`` via ``user_id`` (UUID).
Email lives in auth.users — it is NOT a column on profiles.

Sensitive fields that are **never** exposed:
    - ``aadhaar_encrypted``

Schema inventory:
    - ``ProfileCreate``   — admin-only bulk/single profile creation
    - ``ProfileUpdate``   — self-service or admin profile updates
    - ``ProfileResponse`` — full profile for authenticated contexts
    - ``ProfilePublic``   — safe public projection (no PII)
"""

import datetime as dt
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

# ======================================================================
# Constants
# ======================================================================

GENDER_OPTIONS = ("Male", "Female", "Other", "Prefer not to say")


# ======================================================================
# Create (admin-only)
# ======================================================================

class ProfileCreate(BaseModel):
    """
    Payload for creating a user profile (admin action).

    ``user_id`` is required because the profile is linked to a
    pre-existing Supabase auth.users row.  ``school_id`` comes
    from the JWT — it is **not** accepted in the request body.
    """

    model_config = ConfigDict(extra="forbid")

    user_id: UUID = Field(
        ...,
        description="Supabase auth.users.id for the new user",
    )
    first_name: str | None = Field(
        default=None, max_length=100,
    )
    last_name: str | None = Field(
        default=None, max_length=100,
    )
    phone_number: str | None = Field(
        default=None, max_length=20,
    )
    gender: Literal["Male", "Female", "Other", "Prefer not to say", "male", "female", "other"] | None = (
        Field(default=None)
    )
    date_of_birth: dt.date | None = Field(
        default=None,
        description="Must be ≤ today",
    )
    profile_picture_url: str | None = Field(
        default=None, max_length=2048,
    )
    aadhaar_last4: str | None = Field(
        default=None,
        min_length=4,
        max_length=4,
        pattern=r"^\d{4}$",
        description="Last 4 digits of Aadhaar (for display only)",
    )

    @field_validator("gender")
    @classmethod
    def normalize_gender(cls, v: str | None) -> str | None:
        if v is not None:
            mapping = {"male": "Male", "female": "Female", "other": "Other"}
            return mapping.get(v.lower(), v)
        return v

    @field_validator("date_of_birth")
    @classmethod
    def validate_dob(cls, v: dt.date | None) -> dt.date | None:
        if v is not None and v > dt.datetime.now(tz=dt.timezone.utc).date():
            msg = "date_of_birth cannot be in the future"
            raise ValueError(msg)
        return v

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        if v is not None:
            cleaned = v.strip().replace(" ", "").replace("-", "")
            if len(cleaned) < 10 or len(cleaned) > 15:
                msg = "Phone number must be 10–15 digits"
                raise ValueError(msg)
        return v


# ======================================================================
# Update
# ======================================================================

class ProfileUpdate(BaseModel):
    """
    Partial-update payload for a profile.

    Usable for both self-service updates and admin edits.
    ``user_id`` and ``school_id`` are **never** updatable.
    """

    model_config = ConfigDict(extra="forbid")

    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)
    phone_number: str | None = Field(default=None, max_length=20)
    gender: Literal["Male", "Female", "Other", "Prefer not to say", "male", "female", "other"] | None = (
        Field(default=None)
    )
    date_of_birth: dt.date | None = None
    profile_picture_url: str | None = Field(default=None, max_length=2048)
    aadhaar_last4: str | None = Field(
        default=None, min_length=4, max_length=4, pattern=r"^\d{4}$",
    )

    @field_validator("gender")
    @classmethod
    def normalize_gender(cls, v: str | None) -> str | None:
        if v is not None:
            mapping = {"male": "Male", "female": "Female", "other": "Other"}
            return mapping.get(v.lower(), v)
        return v

    @field_validator("date_of_birth")
    @classmethod
    def validate_dob(cls, v: dt.date | None) -> dt.date | None:
        if v is not None and v > dt.datetime.now(tz=dt.timezone.utc).date():
            msg = "date_of_birth cannot be in the future"
            raise ValueError(msg)
        return v

    @field_validator("phone_number")
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        if v is not None:
            cleaned = v.strip().replace(" ", "").replace("-", "")
            if len(cleaned) < 10 or len(cleaned) > 15:
                msg = "Phone number must be 10–15 digits"
                raise ValueError(msg)
        return v


# ======================================================================
# Response (full — for authenticated contexts)
# ======================================================================

class ProfileResponse(BaseModel):
    """
    Full profile representation for authenticated API responses.

    Excludes ``aadhaar_encrypted`` (raw PII).  ``aadhaar_last4`` is
    included because it is explicitly the safe display fragment.
    """

    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    school_id: int
    first_name: str | None = None
    last_name: str | None = None
    phone_number: str | None = None
    gender: str | None = None
    date_of_birth: dt.date | None = None
    profile_picture_url: str | None = None
    aadhaar_last4: str | None = None

    # Status
    is_active: bool
    email_verified_at: dt.datetime | None = None
    last_login_at: dt.datetime | None = None

    # Timestamps
    created_at: dt.datetime
    updated_at: dt.datetime


# ======================================================================
# Public (safe projection — no PII)
# ======================================================================

class ProfilePublic(BaseModel):
    """
    Public-safe profile projection.

    Excludes all PII: phone number, date of birth, Aadhaar.
    Suitable for cross-user references (e.g. "assigned by" labels).
    """

    model_config = ConfigDict(from_attributes=True)

    user_id: UUID
    first_name: str | None = None
    last_name: str | None = None
    profile_picture_url: str | None = None
    is_active: bool
