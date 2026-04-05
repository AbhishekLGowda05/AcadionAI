"""
Finance Module — Ad-Hoc Charge Schemas (Gap 7)
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import Field, field_validator

from app.modules.finance.schemas.base import BaseSchema, PaginatedResponse


_PositiveMoney = Annotated[
    Decimal,
    Field(gt=Decimal("0")),
]

AdhocChargeType = Literal[
    "library_fine", "lab_damage", "retest_fee", "transport_fine",
    "uniform_damage", "sports_damage", "lost_id_card", "other",
]


class AdhocChargeCreate(BaseSchema):
    """Body for POST /students/{student_id}/adhoc-charges."""
    academic_year_id: int
    amount: _PositiveMoney
    description: str = Field(
        ...,
        max_length=255,
        description="Label on invoice line item.",
    )
    charge_type: AdhocChargeType = "other"
    fee_term_id: int | None = Field(
        None,
        description="NULL = include in next generated invoice regardless of term.",
    )

    @field_validator("description")
    @classmethod
    def validate_description_length(cls, v: str) -> str:
        if len(v) < 5:
            raise ValueError("min_length")
        return v


class AdhocChargeResponse(BaseSchema):
    """Single ad-hoc charge record."""
    id: int
    school_id: int
    student_id: int
    academic_year_id: int
    fee_term_id: int | None = None
    description: str
    amount: Decimal
    charge_type: str
    is_billed: bool
    invoice_id: int | None = None
    billed_at: dt.datetime | None = None
    is_active: bool
    created_by: str | None = None
    created_at: dt.datetime
    updated_at: dt.datetime
