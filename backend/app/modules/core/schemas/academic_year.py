"""
Academic Year Schemas — API Contracts for Academic Year Management

Each school has one or more academic years; exactly one should be active
at any time.  The service layer enforces that invariant.

Schema inventory:
    - ``AcademicYearCreate``   — fields to create a new academic year
    - ``AcademicYearUpdate``   — partially updatable fields
    - ``AcademicYearResponse`` — full read representation
"""

import datetime as dt
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing_extensions import Self  # noqa: UP035 — runtime needs 3.10 compat

# ======================================================================
# Create
# ======================================================================

class AcademicYearCreate(BaseModel):
    """
    Payload for creating a new academic year under a school.

    ``school_id`` is **not** accepted — it comes from the JWT context.
    """

    model_config = ConfigDict(strict=True, extra="forbid")

    name: str = Field(
        ...,
        min_length=2,
        max_length=100,
        description="Human-readable year label, e.g. '2025–2026'",
        examples=["2025–2026"],
    )
    start_date: dt.date = Field(
        ...,
        description="First day of the academic year",
    )
    end_date: dt.date = Field(
        ...,
        description="Last day of the academic year",
    )
    is_active: bool = Field(
        default=False,
        description="Set as the active year (service deactivates the current one)",
    )
    meta_data: dict[str, Any] | None = Field(
        default=None,
        description="Arbitrary metadata (term structure, holidays, etc.)",
    )

    @model_validator(mode="after")
    def validate_date_range(self) -> Self:
        if self.end_date <= self.start_date:
            msg = "end_date must be after start_date"
            raise ValueError(msg)
        return self


# ======================================================================
# Update
# ======================================================================

class AcademicYearUpdate(BaseModel):
    """Partial-update payload for an academic year."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=2, max_length=100)
    start_date: dt.date | None = None
    end_date: dt.date | None = None
    is_active: bool | None = None
    meta_data: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_date_range(self) -> Self:
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.end_date <= self.start_date
        ):
            msg = "end_date must be after start_date"
            raise ValueError(msg)
        return self


# ======================================================================
# Response
# ======================================================================

class AcademicYearResponse(BaseModel):
    """Full academic year representation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    name: str
    start_date: dt.date
    end_date: dt.date
    is_active: bool | None
    meta_data: dict[str, Any] | None
    created_at: dt.datetime | None