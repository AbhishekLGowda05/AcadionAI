"""
Communication Module — TicketSequence Schemas
=============================================

TicketSequenceResponse — Single sequence row returned by admin/internal endpoints

Usage:
    TicketSequence is an internal bookkeeping table — one row per school.
    It tracks the running counter used to generate human-readable ticket
    numbers (e.g., TKT-0042).

    There are no create or update endpoints exposed to the API.
    The sequence is initialised automatically when a school's first ticket
    is created, and incremented atomically by the service layer using
    SELECT ... FOR UPDATE — identical to the receipt book pattern in the
    finance module.

Multi-tenancy:
    school_id is the primary key. One sequence row exists per school.
    Reads are scoped to the authenticated user's school via the service layer.
"""

from __future__ import annotations

import datetime as dt

from app.modules.finance.schemas.base import BaseSchema


# ══════════════════════════════════════════════════════════════════════════════
# Response schemas
# ══════════════════════════════════════════════════════════════════════════════

class TicketSequenceResponse(BaseSchema):
    """
    Sequence state for a school's ticket numbering.

    school_id:            Tenant key — one row per school.
    last_sequence_number: The most recently issued ticket sequence number.
                          The next ticket will receive last_sequence_number + 1.
                          Read-only — incremented atomically by the service layer.
    updated_at:           Timestamp of the last sequence increment.
                          Useful for admin diagnostics and audit.
    """

    school_id: int
    last_sequence_number: int
    updated_at: dt.datetime