"""
StudentMeasurement Schemas — API Contracts for Student Uniform Sizing

Schema inventory:
    Request-facing (client → server):
        - ``StudentMeasurementUpsert`` — PUT /students/{id}/measurements

    Response-facing (server → client):
        - ``StudentMeasurementResponse`` — full measurement record

This is a **uniform sizing** table, not a health or BMI table.
Only shirt, trouser/skirt, and shoe sizes are tracked here.

Design note — upsert semantics
-------------------------------
There is at most one measurement record per student (UNIQUE on ``student_id``).
The endpoint is PUT (upsert): create if none exists, update in place otherwise.
All fields in ``StudentMeasurementUpsert`` are optional because the client can
update any subset of sizing fields independently.

Security note
-------------
``student_id`` comes from the URL path — never in the schema body.
``school_id`` is always injected from the verified JWT.
``id`` and ``updated_at`` are DB-managed.
"""

from __future__ import annotations

import datetime as dt  # noqa: TCH003

from pydantic import BaseModel, ConfigDict, Field

# ======================================================================
# Upsert (PUT)
# ======================================================================

class StudentMeasurementUpsert(BaseModel):
    """
    Payload for PUT /students/{id}/measurements.

    All fields are optional — any subset of sizing information can be
    updated in a single call. The server upserts the record atomically:
    - If no measurement record exists for this student, it is created.
    - If one already exists, only the provided fields are updated.

    ``student_id`` comes from the URL path.
    ``school_id`` comes from the verified JWT.
    """

    model_config = ConfigDict(extra="forbid")

    shirt_size: str | None = Field(
        default=None,
        max_length=20,
        description=(
            "Shirt size for the school uniform. "
            "Accepts standard size labels (e.g. 'S', 'M', 'L', 'XL') or "
            "numeric measurements (e.g. '32', '34')."
        ),
    )
    trouser_skirt_size: str | None = Field(
        default=None,
        max_length=20,
        description=(
            "Trouser or skirt size for the school uniform. "
            "Accepts standard labels or numeric waist/length measurements."
        ),
    )
    shoe_size: str | None = Field(
        default=None,
        max_length=20,
        description=(
            "Shoe size for the school uniform footwear. "
            "Accepts UK, EU, or US size formats (e.g. '5', '38', '6US')."
        ),
    )
    measured_date: dt.date | None = Field(
        default=None,
        description=(
            "Date when the measurements were taken. "
            "Defaults to the current date if not provided."
        ),
    )


# ======================================================================
# Response
# ======================================================================

class StudentMeasurementResponse(BaseModel):
    """
    Full measurement record response for a student.

    ``school_id`` is included for consistency with other response schemas
    that use ``SchoolIsolatedMixin``.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    student_id: int = Field(description="FK → students.student_id")
    school_id: int = Field(description="FK → schools.school_id — tenant isolation key")

    # Sizing data
    shirt_size: str | None = Field(
        default=None,
        description="Shirt size for the school uniform",
    )
    trouser_skirt_size: str | None = Field(
        default=None,
        description="Trouser or skirt size for the school uniform",
    )
    shoe_size: str | None = Field(
        default=None,
        description="Shoe size for the school footwear",
    )

    # Date and timestamp
    measured_date: dt.date | None = Field(
        default=None,
        description="Date when measurements were taken",
    )
    updated_at: dt.datetime | None = Field(
        default=None,
        description="Timestamp of the last update to this measurement record",
    )
