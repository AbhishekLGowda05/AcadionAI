"""
ClassHistory Schemas — API Contracts for Student Class Assignment History

Schema inventory:
    Request-facing (client → server):
        - ``ClassHistoryCreate`` — POST /students/{id}/class-history

    Response-facing (server → client):
        - ``ClassHistoryResponse``  — full record response
        - ``ClassHistoryListItem``  — type alias; history list always needs full context

There is intentionally **no** ``ClassHistoryUpdate`` schema.
Class history records are an immutable append-only audit trail.
They are never mutated via the API after insertion.

Security note
-------------
The following fields are **system-owned** and never accepted from clients:
- ``student_id``   — comes from the URL path
- ``school_id``    — always injected from the verified JWT
- ``created_by``   — always the JWT identity of the staff member performing the action
- ``is_current``   — managed atomically by the service layer:
                     sets False on all previous records, True on the new one
- ``moved_at``     — server-set timestamp
- ``id``           — DB-generated BIGINT PK

Field name note
---------------
The actual DB column for the transfer timestamp is ``moved_at`` (not
``promotion_date``), and the source class column is ``moved_from_class_id``
(not ``previous_class_id`` or ``result``).
"""

from __future__ import annotations

import datetime as dt  # noqa: TCH003
from uuid import UUID  # noqa: TCH003

from pydantic import BaseModel, ConfigDict, Field

# ======================================================================
# Create
# ======================================================================

class ClassHistoryCreate(BaseModel):
    """
    Payload for recording a new class assignment or transfer.

    This is an append-only operation — calling this endpoint creates a new
    history record and marks all previous records for this student as
    ``is_current = False``.

    ``student_id`` comes from the URL path.
    ``school_id``, ``created_by``, ``is_current``, and ``moved_at`` are
    all set by the service layer.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    # Required: destination class and academic year
    class_id: int = Field(
        ...,
        description=(
            "FK → classes.class_id — the class the student is being assigned to. "
            "This becomes the student's current class."
        ),
    )
    academic_year_id: int = Field(
        ...,
        description=(
            "FK → academic_years.id — the academic year this assignment belongs to. "
            "Must match the currently active academic year in most cases."
        ),
    )

    # Optional: transfer context
    moved_from_class_id: int | None = Field(
        default=None,
        description=(
            "FK → classes.class_id — the class the student is moving from. "
            "Leave null for an initial enrollment assignment."
        ),
    )
    reason: str | None = Field(
        default=None,
        max_length=255,
        description=(
            "Reason for the class change. "
            "Examples: 'promoted', 'section_transfer', 'stream_change', 'lateral_entry'."
        ),
    )
    notes: str | None = Field(
        default=None,
        max_length=1000,
        description="Additional admin notes about this class assignment or transfer.",
    )


# ======================================================================
# Response
# ======================================================================

class ClassHistoryResponse(BaseModel):
    """
    Full class history record response.

    ``is_current`` is the key flag — ``True`` on the active assignment,
    ``False`` on all historical records. The client can use this to render
    the student's current class and display their academic timeline.
    """

    model_config = ConfigDict(from_attributes=True)

    # PKs & tenant fields
    id: int
    student_id: int = Field(description="FK → students.student_id")
    school_id: int = Field(description="FK → schools.school_id — tenant isolation key")

    # Assignment details
    class_id: int = Field(
        description="FK → classes.class_id — the class the student was assigned to",
    )
    academic_year_id: int = Field(
        description="FK → academic_years.id — the academic year of this assignment",
    )

    # Transfer context
    moved_from_class_id: int | None = Field(
        default=None,
        description=(
            "FK → classes.class_id — the class the student moved from. "
            "Null for an initial enrollment assignment."
        ),
    )
    moved_at: dt.datetime | None = Field(
        default=None,
        description="Server-set timestamp when this class assignment was recorded.",
    )
    reason: str | None = Field(
        default=None,
        description="Reason recorded for the class change",
    )
    notes: str | None = None

    # Current flag (system-managed, read-only)
    is_current: bool | None = Field(
        default=None,
        description=(
            "Whether this record represents the student's current class assignment. "
            "True on the most recent record; False on all historical records. "
            "Set atomically by the service layer — never sent by the client."
        ),
    )

    # Audit — who performed the action
    created_by: UUID | None = Field(
        default=None,
        description=(
            "UUID of the staff member who recorded this class assignment. "
            "Set from the JWT at the time of creation."
        ),
    )


# ======================================================================
# List item
# ======================================================================

# A student's class history is short (typically one record per academic year)
# and always needs full context to render the timeline.
# The list item is therefore identical to the full response.
ClassHistoryListItem = ClassHistoryResponse
