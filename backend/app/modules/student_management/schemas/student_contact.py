"""
StudentContact Schemas — API Contracts for Student Contact Management

Schema inventory:
    Request-facing (client → server):
        - ``StudentContactCreate``      — POST /students/{id}/contacts
        - ``StudentContactUpdate``      — PATCH /students/{id}/contacts/{cid}
        - ``StudentContactSetPrimary``  — POST /students/{id}/contacts/{cid}/set-primary

    Response-facing (server → client):
        - ``StudentContactResponse``    — full single-record response
        - ``StudentContactListItem``    — type alias; contacts list is always small

Security note
-------------
``student_id`` comes from the URL path — never in the schema body.
This table has no ``school_id`` column; tenant isolation is enforced at
the repository layer by joining through ``students.school_id``.

Field name note
---------------
The actual DB columns are ``name`` (not ``full_name``), ``phone`` (not
``mobile_primary``), and ``is_primary_contact`` (not ``is_primary``).
"""

from __future__ import annotations

import datetime as dt
import re
from enum import Enum
from uuid import UUID  # noqa: TCH003

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field, field_validator

# ======================================================================
# Enums
# ======================================================================

class RelationshipType(str, Enum):  # noqa: UP042
    """
    Maps byte-for-byte to the ``relationship_type`` CHECK constraint on
    ``student_contacts``.  Values are title-cased exactly as the DB stores them.
    """

    father = "Father"
    mother = "Mother"
    guardian = "Guardian"
    grandfather = "Grandfather"
    grandmother = "Grandmother"
    uncle = "Uncle"
    aunt = "Aunt"
    sibling = "Sibling"
    other = "Other"


# ======================================================================
# Constants
# ======================================================================

_PHONE_REGEX = re.compile(r"^\+?[0-9]{10,15}$")
"""Accepts Indian mobile numbers: optional leading '+', 10–15 digits."""


# ======================================================================
# Create
# ======================================================================

class StudentContactCreate(BaseModel):
    """
    Payload for adding a new contact for a student.

    ``student_id`` is taken from the URL path — never include it in
    the request body.
    """

    model_config = ConfigDict(extra="forbid")

    # Required identity fields
    name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Full name of the contact person",
    )
    phone: str = Field(
        ...,
        min_length=10,
        max_length=20,
        description=(
            "Primary phone number. Must match pattern: optional '+', 10–15 digits. "
            "Example: '+919876543210' or '9876543210'."
        ),
    )
    relationship_type: RelationshipType = Field(
        ...,
        description=(
            "Relationship to the student. "
            "Allowed: Father, Mother, Guardian, Grandfather, Grandmother, "
            "Uncle, Aunt, Sibling, Other."
        ),
    )

    # Optional identity / login link
    profile_user_id: UUID | None = Field(
        default=None,
        description=(
            "FK → profiles.user_id. The parent's login account UUID, if they "
            "have a portal account. Leave null if they do not."
        ),
    )
    email: EmailStr | None = Field(
        default=None,
        description="Email address. Used for portal login and notifications.",
    )

    # Contact flags
    is_primary_contact: bool | None = Field(
        default=False,
        description=(
            "Whether this is the primary contact for the student. "
            "Only one contact per student may be primary (service-enforced)."
        ),
    )
    is_emergency_contact: bool | None = Field(
        default=False,
        description="Whether to call this contact in emergencies.",
    )

    # Custody
    has_custody: bool | None = Field(
        default=True,
        description="Whether this contact has legal custody of the student.",
    )
    can_pickup: bool | None = Field(
        default=True,
        description=(
            "Whether this contact is authorised to pick up the student from school. "
            "Used by front desk visitor management."
        ),
    )
    custody_notes: str | None = Field(
        default=None,
        max_length=1000,
        description="Additional notes about custody arrangements or restrictions.",
    )

    # ------------------------------------------------------------------
    # Validators
    # ------------------------------------------------------------------

    @field_validator("phone", mode="after")
    @classmethod
    def phone_must_be_valid(cls, v: str) -> str:
        """Validates Indian mobile number format: optional '+', 10–15 digits."""
        if not _PHONE_REGEX.match(v):
            raise ValueError(
                "phone must be a valid phone number: optional '+' followed by 10–15 digits",
            )
        return v


# ======================================================================
# Update
# ======================================================================

class StudentContactUpdate(BaseModel):
    """
    Partial-update payload for PATCH /students/{id}/contacts/{cid}.

    Every field is optional to support correct PATCH semantics.
    """

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=255)
    phone: str | None = Field(default=None, min_length=10, max_length=20)
    email: EmailStr | None = Field(default=None)
    relationship_type: RelationshipType | None = Field(default=None)
    profile_user_id: UUID | None = Field(
        default=None,
        description="FK → profiles.user_id — parent's portal login UUID",
    )
    is_primary_contact: bool | None = Field(
        default=None,
        description=(
            "Update the primary contact flag. Service layer enforces that "
            "only one contact per student is primary."
        ),
    )
    is_emergency_contact: bool | None = Field(default=None)
    has_custody: bool | None = Field(default=None)
    can_pickup: bool | None = Field(
        default=None,
        description="Update pickup authorisation for this contact.",
    )
    custody_notes: str | None = Field(default=None, max_length=1000)
    is_active: bool | None = Field(
        default=None,
        description="Deactivate (soft-delete) the contact record.",
    )

    # ------------------------------------------------------------------
    # Validators
    # ------------------------------------------------------------------

    @field_validator("phone", mode="after")
    @classmethod
    def phone_must_be_valid(cls, v: str | None) -> str | None:
        if v is not None and not _PHONE_REGEX.match(v):
            raise ValueError(
                "phone must be a valid phone number: optional '+' followed by 10–15 digits",
            )
        return v


# ======================================================================
# Set-primary action schema
# ======================================================================

class StudentContactSetPrimary(BaseModel):
    """
    Payload for POST /students/{id}/contacts/{cid}/set-primary.

    The action is entirely determined by the URL — the server will:
    1. Clear ``is_primary_contact`` on all other contacts for this student.
    2. Set ``is_primary_contact = True`` on this contact.

    An optional ``notes`` field allows the caller to record a reason for
    the change (useful for audit trails).
    """

    model_config = ConfigDict(extra="forbid")

    notes: str | None = Field(
        default=None,
        max_length=500,
        description="Optional reason for changing the primary contact.",
    )


# ======================================================================
# Response
# ======================================================================

class StudentContactResponse(BaseModel):
    """
    Full single-record response for a student contact.

    ``has_portal_access`` is a computed field derived from ``profile_user_id``.
    It gives the frontend the information it needs (does this parent have a
    login?) without exposing the internal UUID FK.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    student_id: int = Field(description="FK → students.student_id")
    profile_user_id: UUID | None = Field(
        default=None,
        description="FK → profiles.user_id — parent's portal login UUID, if any",
    )

    # Identity
    name: str = Field(description="Full name of the contact person")
    phone: str = Field(description="Primary phone number")
    email: str | None = None
    relationship_type: RelationshipType = Field(
        description="Relationship to the student",
    )

    # Flags
    is_primary_contact: bool | None = Field(
        default=None,
        description="Whether this is the primary contact for the student",
    )
    is_emergency_contact: bool | None = Field(
        default=None,
        description="Whether to call this contact in emergencies",
    )
    has_custody: bool | None = Field(
        default=None,
        description="Whether this contact has legal custody of the student",
    )
    can_pickup: bool | None = Field(
        default=None,
        description="Whether this contact is authorised to pick up the student",
    )
    custody_notes: str | None = None
    is_active: bool | None = None

    # Timestamps (inline on model, not from mixin)
    created_at: dt.datetime | None = None
    updated_at: dt.datetime | None = None

    # ------------------------------------------------------------------
    # Computed field — portal access indicator
    # ------------------------------------------------------------------

    @computed_field  # type: ignore[prop-decorator]
    @property
    def has_portal_access(self) -> bool:
        """
        True if this contact has a linked portal login account.

        Derived from whether ``profile_user_id`` is set.
        Provides the frontend with a clean boolean without exposing the UUID.
        """
        return self.profile_user_id is not None


# ======================================================================
# List item
# ======================================================================

# A student's contact list is always small (typically ≤ 5 contacts) and
# always needs full context for the contacts tab UI.
# The list item is therefore identical to the full response.
StudentContactListItem = StudentContactResponse
