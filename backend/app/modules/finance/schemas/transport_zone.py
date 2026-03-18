"""
Finance Module — Transport Zone Schemas
=========================================

Covers:
    TransportFeeZone                    — Zone definition with per-zone amounts
    AssignStopToZoneRequest             — Link a transport_stop to a fee zone
    StudentTransportFeeZoneLogResponse  — Audit log of mid-year zone changes

Design:
    Each school defines its own zone names independently (no shared taxonomy).
    e.g. 'Zone A', 'Nearby', '0-5 km', 'North', 'Bagalgunte area' — all valid.

    Zone amounts are per-billing-term. Frequency (annual vs per_term) is
    controlled by the fee_component.frequency setting on the transport component.

    Mid-year zone changes do NOT retroactively update existing invoices.
    The log is for audit/dispute resolution only.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated

from pydantic import Field

from app.modules.finance.schemas.base import BaseSchema


MoneyAmountNonNeg = Annotated[
    Decimal,
    Field(ge=Decimal("0.00"), max_digits=12, decimal_places=2),
]


# ══════════════════════════════════════════════════════════════════════════════
# TransportFeeZone
# ══════════════════════════════════════════════════════════════════════════════

class TransportFeeZoneCreate(BaseSchema):
    """
    Create a transport fee zone for a school + academic year.

    amount: rupees per billing term for students in this zone.
    zone_name: free-form, school-defined. Unique per (school_id, academic_year_id).
    """
    academic_year_id: int
    zone_name: str          = Field(..., min_length=1, max_length=100,
                                    description="Free-form zone name. e.g. 'Zone A', 'Nearby', '0-5 km'.")
    description: str | None = Field(None, max_length=255,
                                    description="Optional area description. e.g. 'Bagalgunte, Jalahalli, Yeshwanthpur'.")
    amount: MoneyAmountNonNeg = Field(...,
                                      description="Rupees per billing term charged to students in this zone.")
    display_order: int      = Field(0, ge=0, description="UI ordering. Lower = appears first.")


class TransportFeeZoneUpdate(BaseSchema):
    zone_name: str | None       = Field(None, min_length=1, max_length=100)
    description: str | None     = None
    amount: MoneyAmountNonNeg | None = None
    display_order: int | None   = Field(None, ge=0)
    is_active: bool | None      = None


class TransportFeeZoneResponse(BaseSchema):
    id: int
    school_id: int
    academic_year_id: int
    zone_name: str
    description: str | None
    amount: Decimal
    display_order: int
    is_active: bool
    created_at: dt.datetime
    updated_at: dt.datetime


# ══════════════════════════════════════════════════════════════════════════════
# AssignStopToZone
# ══════════════════════════════════════════════════════════════════════════════

class AssignStopToZoneRequest(BaseSchema):
    """
    Assign or remove a transport stop's fee zone.
    Sets transport_stops.fee_zone_id.

    zone_id=None → removes the zone assignment from this stop.

    After this change, the next invoice generation for students with
    this stop will use the new zone amount.
    Previous invoices are NOT affected (immutable).
    """
    zone_id: int | None = Field(
        None,
        description="Zone to assign. NULL = remove zone assignment from this stop.",
    )


# ══════════════════════════════════════════════════════════════════════════════
# StudentTransportFeeZoneLog
# ══════════════════════════════════════════════════════════════════════════════

class StudentTransportFeeZoneLogResponse(BaseSchema):
    """
    Audit record of a mid-year transport stop or zone change for a student.

    Used for dispute resolution. Does NOT affect already-issued invoices.
    New zone applies from the next invoice generation run only.
    """
    id: int
    school_id: int
    student_id: int
    academic_year_id: int
    old_stop_id: int | None
    new_stop_id: int | None
    old_zone_id: int | None
    new_zone_id: int | None
    effective_from: dt.date
    change_reason: str | None
    created_at: dt.datetime
    # Denormalised
    old_zone_name: str | None  = None
    new_zone_name: str | None  = None
    old_stop_name: str | None  = None
    new_stop_name: str | None  = None
    changed_by_name: str | None = None