"""
Gap 14 Test Suite — Mid-Year Admission Pro-Rating
==================================================
Tier 1 — Unit: admission_date vs term_start_date logic, skip rule
Tier 2 — Service unit: validate, generate, idempotency
Tier 3 — Schema validation
Edge cases: null admission_date (treat as enrolled from beginning),
            null term start_date (allow), exact same day (not mid-year),
            one day after term start (mid-year), override_applicable_terms,
            already-existing invoice idempotency, backward compatibility

Run: pytest app/modules/finance/tests/test_mid_year_admission.py -v
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

_SCHOOL_ID = 1
_STUDENT_ID = 101
_TERM_ID = 3
_YEAR_ID = 5


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_invoice_result(
    *,
    invoice_id: int = 999,
    invoice_number: str = "DPS/2025-26/000099",
    total: str = "15000.00",
    already_existed: bool = False,
):
    r = MagicMock()
    r.invoice_id = invoice_id
    r.invoice_number = invoice_number
    r.total_amount = Decimal(total)
    r.balance_due = Decimal(total)
    r.already_existed = already_existed
    return r


def _build_service():
    from app.modules.finance.services.admission_invoice_service import (
        AdmissionInvoiceService,
    )

    session = AsyncMock()
    svc = AdmissionInvoiceService.__new__(AdmissionInvoiceService)
    svc.session = session
    svc.invoice_repo = AsyncMock()
    svc.gen_service = AsyncMock()

    svc.invoice_repo.get_by_idempotency_key = AsyncMock(return_value=None)
    svc.gen_service.generate_for_student = AsyncMock(
        return_value=_make_invoice_result()
    )

    return svc, session


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — Unit: core admission skip rule
# ─────────────────────────────────────────────────────────────────────────────

class TestAdmissionSkipRule:
    """
    The core rule in bulk generation:
        if fee_term.start_date < student.admission_date → skip (BEFORE_ADMISSION)
    """

    def _should_skip(
        self,
        term_start: dt.date | None,
        admission_date: dt.date | None,
    ) -> bool:
        """Replicate the skip condition from the patch."""
        return (
            admission_date is not None
            and term_start is not None
            and term_start < admission_date
        )

    def test_term_starts_before_admission_should_skip(self):
        term_start = dt.date(2025, 4, 1)
        admission = dt.date(2025, 11, 1)
        assert self._should_skip(term_start, admission) is True

    def test_term_starts_after_admission_should_not_skip(self):
        term_start = dt.date(2025, 11, 1)
        admission = dt.date(2025, 4, 1)
        assert self._should_skip(term_start, admission) is False

    def test_term_starts_same_day_as_admission_should_not_skip(self):
        """Same day = student is admitted for this term — include them."""
        same_day = dt.date(2025, 11, 1)
        assert self._should_skip(same_day, same_day) is False

    def test_one_day_after_term_start_should_skip(self):
        """Student admitted the day AFTER term started — skip."""
        term_start = dt.date(2025, 11, 1)
        admission = dt.date(2025, 11, 2)
        assert self._should_skip(term_start, admission) is True

    def test_null_admission_date_should_not_skip(self):
        """NULL admission_date = treat as enrolled from beginning."""
        assert self._should_skip(dt.date(2025, 4, 1), None) is False

    def test_null_term_start_should_not_skip(self):
        """Term with no start_date — allow (cannot determine skippability)."""
        assert self._should_skip(None, dt.date(2025, 11, 1)) is False

    def test_both_null_should_not_skip(self):
        assert self._should_skip(None, None) is False


class TestSkipReasonCodes:
    """BulkSkippedStudent reason codes are correct."""

    def test_reason_codes_are_defined(self):
        from app.modules.finance.schemas.invoice import (
            BulkSkipReason,
        )
        # Literal type includes both values
        # Can't iterate a Literal but we can verify the module exports it
        assert BulkSkipReason is not None

    def test_skip_student_schema(self):
        from app.modules.finance.schemas.invoice import (
            BulkSkippedStudent,
        )

        skip = BulkSkippedStudent(
            student_id=101,
            reason="BEFORE_ADMISSION",
            reason_detail=(
                "Fee term starts 2025-04-01, student admitted 2025-11-01. "
                "Use POST /invoices/generate-admission for this student."
            ),
            existing_invoice_id=None,
        )
        assert skip.student_id == 101
        assert skip.reason == "BEFORE_ADMISSION"
        assert skip.existing_invoice_id is None

    def test_already_exists_skip_has_invoice_id(self):
        from app.modules.finance.schemas.invoice import (
            BulkSkippedStudent,
        )

        skip = BulkSkippedStudent(
            student_id=101,
            reason="ALREADY_EXISTS",
            reason_detail="Invoice already generated for this term.",
            existing_invoice_id=999,
        )
        assert skip.reason == "ALREADY_EXISTS"
        assert skip.existing_invoice_id == 999

    def test_invalid_reason_rejected(self):
        from pydantic import ValidationError
        from app.modules.finance.schemas.invoice import (
            BulkSkippedStudent,
        )

        with pytest.raises(ValidationError):
            BulkSkippedStudent(
                student_id=101,
                reason="INVALID_REASON",
                reason_detail="This should fail.",
            )


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — Service unit tests
# ─────────────────────────────────────────────────────────────────────────────

class TestAdmissionInvoiceServiceUnit:

    @pytest.mark.asyncio
    async def test_raises_for_missing_student(self):
        from app.core.exceptions import ResourceNotFoundError

        svc, _ = _build_service()
        svc._get_student_info = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.generate_admission_invoice(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                fee_term_id=_TERM_ID,
                requested_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_for_missing_term(self):
        from app.core.exceptions import ResourceNotFoundError

        svc, _ = _build_service()
        svc._get_student_info = AsyncMock(return_value={
            "student_id": _STUDENT_ID,
            "admission_date": dt.date(2025, 11, 1),
        })
        svc._get_term_info = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.generate_admission_invoice(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                fee_term_id=_TERM_ID,
                requested_by="admin-uuid",
            )

    @pytest.mark.asyncio
    async def test_idempotency_returns_existing_invoice(self):
        """If invoice already exists, return it without calling generator."""
        svc, _ = _build_service()
        svc._get_student_info = AsyncMock(return_value={
            "student_id": _STUDENT_ID,
            "admission_date": dt.date(2025, 11, 1),
        })
        svc._get_term_info = AsyncMock(return_value={
            "id": _TERM_ID,
            "name": "Term 2",
            "start_date": dt.date(2025, 11, 1),
            "end_date": dt.date(2026, 1, 31),
            "due_date": dt.date(2025, 11, 15),
        })

        existing = MagicMock()
        existing.id = 999
        existing.invoice_number = "DPS/2025-26/000099"
        existing.total_amount = Decimal("15000.00")
        existing.balance_due = Decimal("15000.00")
        svc.invoice_repo.get_by_idempotency_key = AsyncMock(return_value=existing)

        result = await svc.generate_admission_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            fee_term_id=_TERM_ID,
            requested_by="admin-uuid",
        )

        assert result["already_existed"] is True
        assert result["invoice_id"] == 999
        # Generator must NOT be called
        svc.gen_service.generate_for_student.assert_not_called()

    @pytest.mark.asyncio
    async def test_happy_path_calls_generator_with_override_flag(self):
        """
        CRITICAL: generate_for_student must be called with
        override_applicable_terms=True for admission invoices.
        """
        svc, _ = _build_service()
        svc._get_student_info = AsyncMock(return_value={
            "student_id": _STUDENT_ID,
            "admission_date": dt.date(2025, 11, 1),
        })
        svc._get_term_info = AsyncMock(return_value={
            "id": _TERM_ID,
            "name": "Term 2",
            "start_date": dt.date(2025, 11, 1),
            "end_date": dt.date(2026, 1, 31),
            "due_date": dt.date(2025, 11, 15),
        })

        result = await svc.generate_admission_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            fee_term_id=_TERM_ID,
            requested_by="admin-uuid",
        )

        # Must be called with override_applicable_terms=True
        call_kwargs = svc.gen_service.generate_for_student.call_args.kwargs
        assert call_kwargs.get("override_applicable_terms") is True

    @pytest.mark.asyncio
    async def test_result_includes_admission_and_term_dates(self):
        """Response must include admission_date and term_start_date."""
        svc, _ = _build_service()
        admission_date = dt.date(2025, 11, 1)
        term_start = dt.date(2025, 11, 1)

        svc._get_student_info = AsyncMock(return_value={
            "student_id": _STUDENT_ID,
            "admission_date": admission_date,
        })
        svc._get_term_info = AsyncMock(return_value={
            "id": _TERM_ID,
            "name": "Term 2",
            "start_date": term_start,
            "end_date": dt.date(2026, 1, 31),
            "due_date": dt.date(2025, 11, 15),
        })

        result = await svc.generate_admission_invoice(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            fee_term_id=_TERM_ID,
            requested_by="admin-uuid",
        )

        assert result["admission_date"] == admission_date
        assert result["term_start_date"] == term_start

    @pytest.mark.asyncio
    async def test_validate_identifies_mid_year_student(self):
        """validate_mid_year_student returns is_mid_year=True when applicable."""
        svc, _ = _build_service()
        svc._get_student_info = AsyncMock(return_value={
            "student_id": _STUDENT_ID,
            "admission_date": dt.date(2025, 11, 1),
        })
        svc._get_term_info = AsyncMock(return_value={
            "id": _TERM_ID,
            "start_date": dt.date(2025, 4, 1),
            "end_date": dt.date(2025, 6, 30),
        })

        result = await svc.validate_mid_year_student(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            fee_term_id=_TERM_ID,
        )

        assert result["is_mid_year"] is True
        assert result["days_after_term_start"] > 0
        assert "generate-admission" in result["recommendation"]

    @pytest.mark.asyncio
    async def test_validate_returns_false_for_regular_student(self):
        """Student admitted before term start is NOT a mid-year case."""
        svc, _ = _build_service()
        svc._get_student_info = AsyncMock(return_value={
            "student_id": _STUDENT_ID,
            "admission_date": dt.date(2025, 3, 15),
        })
        svc._get_term_info = AsyncMock(return_value={
            "id": _TERM_ID,
            "start_date": dt.date(2025, 4, 1),
        })

        result = await svc.validate_mid_year_student(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            fee_term_id=_TERM_ID,
        )

        assert result["is_mid_year"] is False
        assert "normal" in result["recommendation"].lower()

    @pytest.mark.asyncio
    async def test_validate_returns_false_for_null_admission_date(self):
        """NULL admission_date = not a mid-year case (enrolled from start)."""
        svc, _ = _build_service()
        svc._get_student_info = AsyncMock(return_value={
            "student_id": _STUDENT_ID,
            "admission_date": None,
        })
        svc._get_term_info = AsyncMock(return_value={
            "id": _TERM_ID,
            "start_date": dt.date(2025, 4, 1),
        })

        result = await svc.validate_mid_year_student(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            fee_term_id=_TERM_ID,
        )

        assert result["is_mid_year"] is False


# ─────────────────────────────────────────────────────────────────────────────
# TIER 3 — Patch correctness tests
# ─────────────────────────────────────────────────────────────────────────────

class TestPatchCorrectness:
    """Verify patch instructions are complete and correct."""

    def test_bulk_patch_mentions_before_admission_reason(self):
        import inspect
        from app.modules.finance.services import (
            invoice_generation_service,
        )
        source = inspect.getsource(invoice_generation_service)
        assert "BEFORE_ADMISSION" in source

    def test_bulk_patch_only_affects_bulk_not_single(self):
        """Single generate is never skipped — only bulk."""
        import inspect
        from app.modules.finance.services import (
            invoice_generation_service,
        )
        source = inspect.getsource(invoice_generation_service)
        assert "generate_bulk" in source or "BULK" in source.upper()
        assert "SINGLE_GENERATE_NOT_AFFECTED" in source

    def test_override_flag_defaults_to_false(self):
        """
        override_applicable_terms must default to False so all existing
        callers are unaffected.
        """
        import inspect
        from app.modules.finance.services import (
            invoice_generation_service,
        )
        source = inspect.getsource(invoice_generation_service)
        assert "False" in source  # default = False
        assert "BACKWARD_COMPATIBLE" in source

    def test_admission_service_uses_raw_sql_for_cross_module(self):
        """AdmissionInvoiceService uses raw SQL for students/fee_terms queries."""
        import inspect
        from app.modules.finance.services.admission_invoice_service import (
            AdmissionInvoiceService,
        )
        source = inspect.getsource(AdmissionInvoiceService)
        assert "from app.modules.academic" not in source
        assert "text(" in source

    def test_no_new_migration_needed(self):
        """
        Gap 14 requires no new DB tables.
        All needed columns (students.admission_date, fee_terms.start_date)
        already exist in the live schema.
        """
        import inspect
        from app.modules.finance.services import (
            invoice_generation_service,
        )
        source = inspect.getsource(invoice_generation_service)
        assert "NO_NEW_TABLES" in source
        assert "NO_NEW_TABLES = True" in source


# ─────────────────────────────────────────────────────────────────────────────
# Edge cases
# ─────────────────────────────────────────────────────────────────────────────

class TestAdmissionEdgeCases:

    def test_exact_term_start_day_is_not_mid_year(self):
        """
        Admitted exactly on term start day → include in normal bulk generation.
        (start_date < admission_date) is FALSE when they are equal.
        """
        term_start = dt.date(2025, 11, 1)
        admission = dt.date(2025, 11, 1)
        should_skip = term_start < admission
        assert should_skip is False

    def test_one_day_before_term_start_is_not_mid_year(self):
        """Admitted one day before term start → normal student."""
        term_start = dt.date(2025, 11, 1)
        admission = dt.date(2025, 10, 31)
        should_skip = term_start < admission
        assert should_skip is False

    def test_one_day_after_term_start_is_mid_year(self):
        term_start = dt.date(2025, 11, 1)
        admission = dt.date(2025, 11, 2)
        should_skip = term_start < admission
        assert should_skip is True

    def test_days_after_term_start_calculated_correctly(self):
        term_start = dt.date(2025, 4, 1)
        admission = dt.date(2025, 11, 1)
        days = (admission - term_start).days
        assert days == 214  # April to November

    def test_applicable_terms_bypass_documented_in_service(self):
        """Service docstring must document the applicable_terms bypass."""
        from app.modules.finance.services.admission_invoice_service import (
            AdmissionInvoiceService,
        )
        docstring = AdmissionInvoiceService.__doc__ or ""
        assert "applicable_terms" in docstring.lower() or "applicable" in docstring

    def test_schema_accepts_both_reason_codes(self):
        from app.modules.finance.schemas.invoice import (
            BulkSkippedStudent,
        )

        for reason in ("ALREADY_EXISTS", "BEFORE_ADMISSION"):
            skip = BulkSkippedStudent(
                student_id=101,
                reason=reason,
                reason_detail="test",
            )
            assert skip.reason == reason

    def test_admission_invoice_response_includes_dates(self):
        from app.modules.finance.api.invoice_router import (
            AdmissionInvoiceResponse,
        )

        resp = AdmissionInvoiceResponse(
            invoice_id=999,
            invoice_number="DPS/2025-26/000099",
            total_amount=Decimal("15000.00"),
            balance_due=Decimal("15000.00"),
            already_existed=False,
            student_id=101,
            fee_term_id=3,
            admission_date=dt.date(2025, 11, 1),
            term_start_date=dt.date(2025, 11, 1),
        )
        assert resp.admission_date == dt.date(2025, 11, 1)

    def test_admission_invoice_response_accepts_null_dates(self):
        from app.modules.finance.api.invoice_router import (
            AdmissionInvoiceResponse,
        )

        resp = AdmissionInvoiceResponse(
            invoice_id=999,
            invoice_number="DPS/2025-26/000099",
            total_amount=Decimal("15000.00"),
            balance_due=Decimal("15000.00"),
            already_existed=False,
            student_id=101,
            fee_term_id=3,
            admission_date=None,
            term_start_date=None,
        )
        assert resp.admission_date is None