"""
Finance Module — Tally Ledger Mapping Schemas
==============================================

Covers:
    TallyLedgerMapping — Maps fee components to Tally ledger names

Resolution priority used by TallyExportService:
    1. school_id + component_id matches + voucher_type matches  (most specific)
    2. school_id + component_id IS NULL + voucher_type matches  (school default)
    3. Raise TallyMappingMissingError

The tally_ledger value must be the EXACT ledger name as it appears in the
school's Tally company. A spelling mismatch causes Tally import failures.
"""

from __future__ import annotations

import datetime as dt

from pydantic import Field

from app.modules.finance.enums import TallyVoucherType
from app.modules.finance.schemas.base import BaseSchema


class TallyLedgerMappingCreate(BaseSchema):
    """
    Map a fee component (or fallback) to a Tally ledger name.

    component_id=None: default/fallback mapping for all components under this voucher_type.
    component_id=X:    overrides the default for component X only.
    """
    component_id: int | None       = Field(None,
                                           description="NULL = default fallback. Set for component-specific override.")
    voucher_type: TallyVoucherType = Field(TallyVoucherType.RECEIPT)
    tally_ledger: str              = Field(..., min_length=1, max_length=100,
                                           description="Exact ledger name in Tally. e.g. 'Tuition Fee Income'. "
                                                       "Must match Tally exactly — case-sensitive.")
    tally_group: str | None        = Field(None, max_length=100,
                                           description="Optional Tally group/parent. e.g. 'Income from Operations'.")


class TallyLedgerMappingUpdate(BaseSchema):
    tally_ledger: str | None  = Field(None, min_length=1, max_length=100)
    tally_group: str | None   = None
    is_active: bool | None    = None


class TallyLedgerMappingResponse(BaseSchema):
    id: int
    school_id: int
    component_id: int | None
    voucher_type: TallyVoucherType
    tally_ledger: str
    tally_group: str | None
    is_active: bool
    created_at: dt.datetime
    # Denormalised
    component_name: str | None = Field(None, description="NULL for default/fallback mappings")
    is_default_mapping: bool   = Field(False, description="True when component_id is NULL")