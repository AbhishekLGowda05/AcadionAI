"""
Profile Schemas — API Contracts for User Identity Management

The ``Profile`` table maps to Supabase ``auth.users`` via ``user_id`` (UUID).
Email lives in auth.users — it is NOT a column on profiles.

Sensitive fields that are **never** exposed:
    - ``aadhaar_encrypted``

Schema inventory:
    - ``ProfileCreate``              — admin-only bulk/single profile creation
    - ``ProfileUpdate``              — self-service or admin profile updates
    - ``ProfileResponse``            — full profile for authenticated contexts
    - ``ProfilePublic``              — safe public projection (no PII)
    - ``CreateStaffRequest``         — create staff profile with role (dual-path)
    - ``DeactivateAndRevokeResponse``— response after deactivation + role revocation
    - ``AadhaarUpdateRequest``         — full Aadhaar encrypt-and-store payload
    - ``CreateUserWithAuthRequest``  — create user in both Supabase Auth and DB
    - ``BulkImportUserRecord``       — single row in a bulk import batch
    - ``BulkImportRequest``          — bulk import batch payload
    - ``BulkImportJobResponse``      — immediate response for submitted bulk job
    - ``BulkImportStatusResponse``   — polling response for bulk import status
"""

import datetime as dt
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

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


class AadhaarUpdateRequest(BaseModel):
    """Encrypt-and-store payload for a full Aadhaar number (12 digits)."""

    model_config = ConfigDict(extra="forbid")

    aadhaar: str = Field(
        ...,
        min_length=12,
        max_length=12,
        pattern=r"^\d{12}$",
        description="12-digit Aadhaar number",
    )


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
    username: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    phone_number: str | None = None
    gender: str | None = None
    date_of_birth: dt.date | None = None
    profile_picture_url: str | None = None
    aadhaar_last4: str | None = None

    # Status
    is_active: bool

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
    username: str | None = None
    first_name: str | None = None
    last_name: str | None = None
    profile_picture_url: str | None = None
    is_active: bool


# ======================================================================
# Staff Creation & Deactivation
# ======================================================================

class CreateStaffRequest(BaseModel):
    """
    Payload for admin to create a staff profile with a role.

    Supports two creation paths:

    **Legacy (user_id provided):** The Supabase auth user already exists.
    Only the database profile and role assignment are created.

    **New (username + initial_password provided):** A new Supabase auth
    user is created atomically alongside the database profile.  The
    dummy email ``{username}.{school_id}@acadion.internal`` is
    synthesised internally and never exposed.

    If neither ``user_id`` nor ``username``+``initial_password`` are
    provided, validation raises a clear error.
    """

    model_config = ConfigDict(extra="forbid")

    user_id: UUID | None = Field(
        default=None,
        description="Pre-existing Supabase auth.users ID (legacy path)",
    )
    username: str | None = Field(
        default=None,
        min_length=3,
        max_length=50,
        pattern=r"^[a-z0-9_]+$",
        description="Lowercase alphanumeric + underscores only (new auth path)",
    )
    initial_password: str | None = Field(
        default=None,
        min_length=8,
        description="Initial password for the new Supabase auth user",
    )
    role_name: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Role to assign (e.g. 'teacher', 'accountant')",
    )
    first_name: str | None = Field(default=None, max_length=100)
    last_name: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def validate_creation_path(self) -> "CreateStaffRequest":
        """Ensure either user_id or username+initial_password is provided."""
        has_user_id = self.user_id is not None
        has_auth_fields = self.username is not None and self.initial_password is not None
        if not has_user_id and not has_auth_fields:
            msg = (
                "Either 'user_id' (legacy path) or both 'username' and "
                "'initial_password' (new auth path) must be provided"
            )
            raise ValueError(msg)
        return self


class DeactivateAndRevokeResponse(BaseModel):
    """Response after deactivating a profile and revoking all roles."""

    user_id: str
    is_active: bool = False
    roles_revoked: bool = True


# ======================================================================
# Auth-Ready User Creation
# ======================================================================

# Valid role names from roles_definition table
VALID_ROLE_NAMES = (
    "admin", "teacher", "parent", "student",
    "front_office", "accountant", "librarian", "transport_admin",
)


class CreateUserWithAuthRequest(BaseModel):
    """
    Schema for creating a complete user across both Supabase Auth
    and the PostgreSQL database in a single atomic operation.

    Used by the Auth module's user creation flow.  The dummy email
    ``{username}.{school_id}@acadion.internal`` is synthesised
    internally and never exposed in any response.
    """

    model_config = ConfigDict(extra="forbid")

    username: str = Field(
        ...,
        min_length=3,
        max_length=50,
        pattern=r"^[a-z0-9_]+$",
        description="Lowercase alphanumeric and underscores only",
    )
    initial_password: str = Field(
        ...,
        min_length=8,
        description="Password for the new Supabase auth user (min 8 chars)",
    )
    first_name: str = Field(..., max_length=100)
    last_name: str = Field(..., max_length=100)
    phone_number: str | None = Field(default=None, max_length=20)
    gender: Literal[
        "Male", "Female", "Other", "Prefer not to say",
        "male", "female", "other",
    ] | None = Field(default=None)
    date_of_birth: dt.date | None = Field(
        default=None,
        description="Must be ≤ today",
    )
    role_name: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Must be one of the valid platform roles",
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

    @field_validator("role_name")
    @classmethod
    def validate_role_name(cls, v: str) -> str:
        if v not in VALID_ROLE_NAMES:
            msg = f"role_name must be one of {VALID_ROLE_NAMES}, got '{v}'"
            raise ValueError(msg)
        return v


class BulkImportUserRecord(BaseModel):
    """
    Represents a single row in a bulk import batch.

    Same fields as ``CreateUserWithAuthRequest`` — each record
    creates a user in both Supabase Auth and the database.
    """

    model_config = ConfigDict(extra="forbid")

    username: str = Field(
        ...,
        min_length=3,
        max_length=50,
        pattern=r"^[a-z0-9_]+$",
        description="Lowercase alphanumeric and underscores only",
    )
    initial_password: str = Field(
        ...,
        min_length=8,
        description="Password for the new Supabase auth user",
    )
    first_name: str = Field(..., max_length=100)
    last_name: str = Field(..., max_length=100)
    phone_number: str | None = Field(default=None, max_length=20)
    gender: Literal[
        "Male", "Female", "Other", "Prefer not to say",
        "male", "female", "other",
    ] | None = Field(default=None)
    date_of_birth: dt.date | None = Field(default=None)
    role_name: str = Field(
        ...,
        min_length=1,
        max_length=50,
        description="Role to assign (e.g. 'teacher', 'student')",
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

    @field_validator("role_name")
    @classmethod
    def validate_role_name(cls, v: str) -> str:
        if v not in VALID_ROLE_NAMES:
            msg = f"role_name must be one of {VALID_ROLE_NAMES}, got '{v}'"
            raise ValueError(msg)
        return v


class BulkImportRequest(BaseModel):
    """
    Payload for submitting a bulk user import job.

    Contains a list of user records (1–500) and the user type
    classification for the entire batch.
    """

    model_config = ConfigDict(extra="forbid")

    records: list[BulkImportUserRecord] = Field(
        ...,
        min_length=1,
        max_length=500,
        description="List of user records to import (1–500)",
    )
    user_type: Literal["teacher", "student", "staff", "parent"] = Field(
        ...,
        description="Type classification for all users in this batch",
    )


class BulkImportJobResponse(BaseModel):
    """
    Immediate response when a bulk import job is submitted.

    The job runs asynchronously — poll ``BulkImportStatusResponse``
    for progress.
    """

    job_id: str = Field(..., description="Unique job identifier for polling")
    status: str = Field(..., description="Initial status (typically 'pending')")
    total: int = Field(..., description="Total records submitted")
    message: str = Field(..., description="Human-readable status message")


class BulkImportStatusResponse(BaseModel):
    """
    Polling response for a bulk import job's current status.

    Includes per-row error details for failed records.
    """

    model_config = ConfigDict(from_attributes=True)

    job_id: str
    status: Literal["pending", "running", "completed", "failed"]
    total: int
    processed: int
    succeeded: int
    failed: int
    errors: list[dict[str, str | int]] = Field(
        default_factory=list,
        description="List of dicts with 'row_index' (int) and 'reason' (str) keys",
    )
    school_id: int
