"""
Communication Module — Announcement Schemas
============================================

AnnouncementCreate        — Body for POST /announcements
AnnouncementUpdate        — Body for PATCH /announcements/{id} (all fields optional)
AnnouncementResponse      — Single announcement returned by GET endpoints
ReactToAnnouncementRequest — Body for POST /announcements/{id}/reactions
AnnouncementPage          — Paginated list alias

Approval workflow:
    Announcements may require approval before becoming visible.
    approval_status transitions: draft → pending → approved/rejected → published.
    The status field is read-only in responses; transitions are driven by
    dedicated action endpoints (submit, approve, reject, publish).

Audience targeting:
    target_audience scopes the broadcast broadly ('all', 'students', etc.).
    class_id narrows to a specific class within that audience.
    subject_id further narrows to a specific subject within the class.

Reaction counter:
    reaction_count is a denormalised DB counter maintained by a trigger.
    It is read-only and MUST NOT be set from application code.

View counter:
    view_count is approximate (non-deduplicated). Read-only in responses.
"""

from __future__ import annotations

import datetime as dt
from uuid import UUID

from pydantic import Field, field_validator

from app.modules.finance.schemas.base import BaseSchema, PaginatedResponse
from app.modules.communication.constants import (
    ALLOWED_AUDIENCES,
    ALLOWED_PRIORITIES,
    ALLOWED_REACTIONS,
)


# ══════════════════════════════════════════════════════════════════════════════
# Request schemas
# ══════════════════════════════════════════════════════════════════════════════

class AnnouncementCreate(BaseSchema):
    """
    Body for POST /announcements

    Creates a new announcement in draft state.
    school_id is always sourced from the verified JWT — never from this body.
    """

    title: str = Field(
        ...,
        min_length=3,
        max_length=500,
        description="Announcement headline shown in the notification and list view.",
    )
    content: str | None = Field(
        None,
        description=(
            "Full body text of the announcement. Optional — push-only notices "
            "may omit this field."
        ),
    )
    attachment_urls: list[str] | None = Field(
        None,
        description=(
            "Array of Cloudflare R2 URLs for attached files. "
            "Files must be uploaded to R2 before creating the announcement."
        ),
    )
    target_audience: str | None = Field(
        None,
        description=(
            "Broad audience scope. Allowed: 'all' | 'students' | 'parents' | "
            "'teachers' | 'staff'. NULL = unspecified."
        ),
    )
    priority: str | None = Field(
        None,
        description="Display priority hint. Allowed: 'low' | 'normal' | 'high' | 'urgent'.",
    )
    class_id: int | None = Field(
        None,
        description=(
            "Optional: Restricts this announcement to a specific class. "
            "Used by teachers posting class-specific notices."
        ),
    )
    subject_id: int | None = Field(
        None,
        description=(
            "Optional: Scopes the announcement to a specific subject within "
            "the class. Requires class_id to be meaningful."
        ),
    )
    academic_year_id: int | None = Field(
        None,
        description=(
            "Optional: Academic year this announcement belongs to. "
            "NULL = not year-scoped (e.g. emergency notices)."
        ),
    )

    @field_validator("target_audience")
    @classmethod
    def validate_target_audience(cls, v: str | None) -> str | None:
        if v is not None and v not in ALLOWED_AUDIENCES:
            raise ValueError(
                f"target_audience must be one of {sorted(ALLOWED_AUDIENCES)}"
            )
        return v

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str | None) -> str | None:
        if v is not None and v not in ALLOWED_PRIORITIES:
            raise ValueError(
                f"priority must be one of {sorted(ALLOWED_PRIORITIES)}"
            )
        return v


class AnnouncementUpdate(BaseSchema):
    """
    Body for PATCH /announcements/{announcement_id}

    Every field is optional.  Only fields explicitly present in the request
    body are written to the database (enforced via model_dump(exclude_unset=True)
    in the router).  Sending an empty object {} is a valid no-op.

    approval_status transitions must go through the dedicated action endpoints
    (approve, publish) — this schema intentionally omits that field.
    """

    title: str | None = Field(
        None,
        min_length=3,
        max_length=500,
        description="Announcement headline. Omit to leave unchanged.",
    )
    content: str | None = Field(
        None,
        description="Full body text. Omit to leave unchanged.",
    )
    attachment_urls: list[str] | None = Field(
        None,
        description="Array of Cloudflare R2 URLs. Omit to leave unchanged.",
    )
    target_audience: str | None = Field(
        None,
        description=(
            "Broad audience scope. Allowed: 'all' | 'students' | 'parents' | "
            "'teachers' | 'staff'. Omit to leave unchanged."
        ),
    )
    priority: str | None = Field(
        None,
        description="Display priority hint. Allowed: 'low' | 'normal' | 'high' | 'urgent'. Omit to leave unchanged.",
    )
    class_id: int | None = Field(
        None,
        description="Restricts announcement to a specific class. Omit to leave unchanged.",
    )
    subject_id: int | None = Field(
        None,
        description="Scopes announcement to a specific subject. Omit to leave unchanged.",
    )
    academic_year_id: int | None = Field(
        None,
        description="Academic year this announcement belongs to. Omit to leave unchanged.",
    )

    @field_validator("target_audience")
    @classmethod
    def validate_target_audience(cls, v: str | None) -> str | None:
        if v is not None and v not in ALLOWED_AUDIENCES:
            raise ValueError(
                f"target_audience must be one of {sorted(ALLOWED_AUDIENCES)}"
            )
        return v

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str | None) -> str | None:
        if v is not None and v not in ALLOWED_PRIORITIES:
            raise ValueError(
                f"priority must be one of {sorted(ALLOWED_PRIORITIES)}"
            )
        return v


# ══════════════════════════════════════════════════════════════════════════════
# Action schemas
# ══════════════════════════════════════════════════════════════════════════════

class ReactToAnnouncementRequest(BaseSchema):
    """
    Body for POST /announcements/{announcement_id}/react

    Adds or changes the authenticated user's emoji reaction on an announcement.
    To change reaction: POST again with a different emoji — the service layer
    performs an UPDATE on the existing message_reactions row.
    To remove reaction: handled by a separate DELETE endpoint (no body needed).
    """

    reaction: str = Field(
        ...,
        description=(
            f"Emoji to react with. Allowed: {sorted(ALLOWED_REACTIONS)}. "
            "Must be exactly one emoji character (1–10 chars enforced by DB)."
        ),
    )

    @field_validator("reaction")
    @classmethod
    def validate_reaction(cls, v: str) -> str:
        if v not in ALLOWED_REACTIONS:
            raise ValueError(
                f"reaction must be one of {sorted(ALLOWED_REACTIONS)}"
            )
        return v


# ══════════════════════════════════════════════════════════════════════════════
# Response schemas
# ══════════════════════════════════════════════════════════════════════════════

class AnnouncementResponse(BaseSchema):
    """
    Single announcement object returned by list and detail endpoints.

    reaction_count and view_count are read-only denormalised counters.
    They reflect the DB trigger value and the service-layer increment
    respectively. The frontend must never write to these fields.
    """

    id: int
    school_id: int

    # Core content
    title: str
    content: str | None = None
    attachment_urls: list[str] | None = None

    # Audience targeting
    target_audience: str | None = None
    class_id: int | None = None
    subject_id: int | None = None
    academic_year_id: int | None = None

    # Priority and status
    is_active: bool
    priority: str | None = None
    requires_approval: bool
    approval_status: str | None = None

    # Attribution
    created_by: UUID | None = None     # UUID of creator
    approved_by: UUID | None = None    # UUID of approver
    published_at: dt.datetime | None = None

    # Engagement counters (read-only)
    reaction_count: int
    view_count: int

    # Timestamp
    created_at: dt.datetime


# ── Convenience type for paginated list endpoints ─────────────────────────────
AnnouncementPage = PaginatedResponse[AnnouncementResponse]


# ══════════════════════════════════════════════════════════════════════════════
# Query schemas
# ══════════════════════════════════════════════════════════════════════════════

class AnnouncementQuery(BaseSchema):
    """
    Query parameters for GET /announcements

    All fields are optional — omitting a field applies no filter for that
    dimension.  class_id, target_audience, priority, and academic_year_id
    narrow the result set; limit/offset drive server-side pagination.
    """

    class_id: int | None = Field(
        None,
        description="Filter announcements scoped to this class.",
    )
    target_audience: str | None = Field(
        None,
        description=(
            f"Filter by audience scope. Allowed: {sorted(ALLOWED_AUDIENCES)}."
        ),
    )
    priority: str | None = Field(
        None,
        description=f"Filter by priority. Allowed: {sorted(ALLOWED_PRIORITIES)}.",
    )
    academic_year_id: int | None = Field(
        None,
        description="Filter announcements belonging to this academic year.",
    )
    limit: int = Field(
        50,
        ge=1,
        le=200,
        description="Maximum number of records to return (1–200). Default: 50.",
    )
    offset: int = Field(
        0,
        ge=0,
        description="Number of records to skip for pagination. Default: 0.",
    )

    @field_validator("target_audience")
    @classmethod
    def validate_target_audience(cls, v: str | None) -> str | None:
        if v is not None and v not in ALLOWED_AUDIENCES:
            raise ValueError(
                f"target_audience must be one of {sorted(ALLOWED_AUDIENCES)}"
            )
        return v

    @field_validator("priority")
    @classmethod
    def validate_priority(cls, v: str | None) -> str | None:
        if v is not None and v not in ALLOWED_PRIORITIES:
            raise ValueError(
                f"priority must be one of {sorted(ALLOWED_PRIORITIES)}"
            )
        return v