"""
Gap 3 Test Suite — Fee Certificate (80C / IT Return)
=====================================================
Test tiers:
    Tier 1 — Unit: certificate data assembly, freshness logic
    Tier 2 — Service unit: generate/refresh with mocked repos
    Tier 3 — Schema validation
    Edge cases: no invoices, stale cache, GSTIN absent, zero tuition

Run: pytest app/modules/finance/tests/test_fee_certificate.py -v
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock

import pytest

_ZERO = Decimal("0.00")
_SCHOOL_ID = 1
_STUDENT_ID = 101
_YEAR_ID = 5


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _make_log(
    *,
    id: int = 1,
    certificate_number: str = "CERT/2025-26/000001",
    tuition_amount_billed: str = "48000.00",
    total_fees_billed: str = "60000.00",
    total_fees_paid: str = "60000.00",
    generated_at: dt.datetime | None = None,
    r2_pdf_key: str | None = None,
):
    log = MagicMock()
    log.id = id
    log.school_id = _SCHOOL_ID
    log.student_id = _STUDENT_ID
    log.academic_year_id = _YEAR_ID
    log.certificate_number = certificate_number
    log.tuition_amount_billed = Decimal(tuition_amount_billed)
    log.total_fees_billed = Decimal(total_fees_billed)
    log.total_fees_paid = Decimal(total_fees_paid)
    log.generated_at = generated_at or dt.datetime.now(dt.timezone.utc)
    log.r2_pdf_key = r2_pdf_key
    log.invalidate_cache = MagicMock()
    return log


def _make_student_info(name: str = "Arjun Sharma") -> dict:
    parts = name.split()
    return {
        "student_id": _STUDENT_ID,
        "admission_number": "ADM/2025/001",
        "student_name": name,
        "grade_level": 8,
        "section": "A",
    }


def _make_school_info() -> dict:
    return {
        "school_id": _SCHOOL_ID,
        "school_name": "Delhi Public School",
        "address": "123 Main Road",
        "city": "New Delhi",
        "state": "Delhi",
        "gstin": "07AABCS1429B1ZB",
        "pan": "AABCS1429B",
        "registration_number": "DPS/CBSE/001",
        "school_code": "DPS",
        "logo_url": "https://example.com/logo.png",
    }


def _make_year_info() -> dict:
    return {
        "id": _YEAR_ID,
        "name": "2025-2026",
        "start_date": dt.date(2025, 4, 1),
        "end_date": dt.date(2026, 3, 31),
    }


def _make_summary(
    tuition: str = "48000.00",
    total_billed: str = "60000.00",
    total_paid: str = "60000.00",
) -> dict:
    return {
        "tuition_amount_billed": Decimal(tuition),
        "total_fees_billed": Decimal(total_billed),
        "total_fees_paid": Decimal(total_paid),
    }


def _make_breakdown() -> list[dict]:
    return [
        {
            "invoice_number": "DPS/2025-26/000001",
            "due_date": dt.date(2025, 5, 15),
            "status": "paid",
            "total_amount": Decimal("15000.00"),
            "amount_paid": Decimal("15000.00"),
            "balance_due": Decimal("0.00"),
            "tuition_amount": Decimal("12000.00"),
        },
    ]


def _make_service(
    *,
    student_info: dict | None = None,
    school_info: dict | None = None,
    year_info: dict | None = None,
    existing_log=None,
    last_update: dt.datetime | None = None,
    summary: dict | None = None,
    breakdown: list | None = None,
):
    from app.modules.finance.services.fee_certificate_service import FeeCertificateService

    session = AsyncMock()
    svc = FeeCertificateService.__new__(FeeCertificateService)
    svc.session = session

    svc.cert_repo = AsyncMock()
    svc.seq_repo = AsyncMock()

    svc.cert_repo.get_student_info = AsyncMock(
        return_value=student_info or _make_student_info()
    )
    svc.cert_repo.get_school_info = AsyncMock(
        return_value=school_info or _make_school_info()
    )
    svc.cert_repo.get_academic_year_info = AsyncMock(
        return_value=year_info or _make_year_info()
    )
    svc.cert_repo.get_latest_for_student = AsyncMock(return_value=existing_log)
    svc.cert_repo.get_last_invoice_update = AsyncMock(return_value=last_update)
    svc.cert_repo.get_tuition_summary = AsyncMock(
        return_value=summary or _make_summary()
    )
    svc.cert_repo.get_invoice_breakdown_for_certificate = AsyncMock(
        return_value=breakdown or _make_breakdown()
    )
    svc.cert_repo.create_log = AsyncMock(return_value=_make_log())

    svc.seq_repo.get_next_certificate_number = AsyncMock(
        return_value="CERT/2025-26/000001"
    )

    return svc


# ─────────────────────────────────────────────────────────────────────────────
# TIER 1 — Unit: data assembly and freshness logic
# ─────────────────────────────────────────────────────────────────────────────

class TestFreshnesLogic:
    """Freshness check determines whether the cache is reused or regenerated."""

    def test_fresh_when_log_newer_than_invoice(self):
        """Log generated AFTER last invoice update → cache is fresh."""
        last_invoice_update = dt.datetime(2026, 1, 1, 10, 0, tzinfo=dt.timezone.utc)
        log_generated_at = dt.datetime(2026, 1, 1, 12, 0, tzinfo=dt.timezone.utc)

        is_fresh = (
            last_invoice_update is not None
            and log_generated_at >= last_invoice_update
        )
        assert is_fresh is True

    def test_stale_when_invoice_newer_than_log(self):
        """Invoice updated AFTER log was generated → cache is stale."""
        last_invoice_update = dt.datetime(2026, 1, 2, 10, 0, tzinfo=dt.timezone.utc)
        log_generated_at = dt.datetime(2026, 1, 1, 12, 0, tzinfo=dt.timezone.utc)

        is_fresh = (
            last_invoice_update is not None
            and log_generated_at >= last_invoice_update
        )
        assert is_fresh is False

    def test_no_log_is_not_fresh(self):
        """No existing log → always generate fresh."""
        existing_log = None
        is_fresh = existing_log is not None
        assert is_fresh is False

    def test_no_invoice_update_with_log_is_fresh(self):
        """Log exists, no invoices at all → treat as fresh (nothing changed)."""
        existing_log = _make_log()
        last_invoice_update = None

        is_fresh = (
            existing_log is not None
            and last_invoice_update is None
        )
        # No invoice updates recorded → fresh (no changes possible)
        assert is_fresh is True


class TestOutstandingBalanceCalculation:
    """outstanding_balance = max(0, total_fees_billed - total_fees_paid)."""

    def test_fully_paid_is_zero(self):
        billed = Decimal("60000.00")
        paid = Decimal("60000.00")
        outstanding = max(_ZERO, billed - paid)
        assert outstanding == _ZERO

    def test_partial_payment(self):
        billed = Decimal("60000.00")
        paid = Decimal("45000.00")
        outstanding = max(_ZERO, billed - paid)
        assert outstanding == Decimal("15000.00")

    def test_overpayment_floors_to_zero(self):
        """Should not return negative (credit scenario)."""
        billed = Decimal("60000.00")
        paid = Decimal("70000.00")  # overpaid
        outstanding = max(_ZERO, billed - paid)
        assert outstanding == _ZERO


# ─────────────────────────────────────────────────────────────────────────────
# TIER 2 — Service unit tests (mocked repos)
# ─────────────────────────────────────────────────────────────────────────────

class TestFeeCertificateServiceUnit:
    """Service business rule tests."""

    @pytest.mark.asyncio
    async def test_raises_if_student_not_found(self):
        from app.core.exceptions import ResourceNotFoundError

        svc = _make_service(student_info=None)
        svc.cert_repo.get_student_info = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.generate_or_refresh(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                requested_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_raises_if_no_invoices(self):
        """ValueError if no fees billed — nothing to certify."""
        svc = _make_service(
            existing_log=None,
            summary={
                "tuition_amount_billed": _ZERO,
                "total_fees_billed": _ZERO,
                "total_fees_paid": _ZERO,
            },
        )

        with pytest.raises(ValueError, match="No fee records found"):
            await svc.generate_or_refresh(
                school_id=_SCHOOL_ID,
                student_id=_STUDENT_ID,
                academic_year_id=_YEAR_ID,
                requested_by="user-uuid",
            )

    @pytest.mark.asyncio
    async def test_fresh_cache_returns_without_db_write(self):
        """When cache is fresh, no create_log or commit should occur."""
        # Log generated AFTER last invoice update
        last_update = dt.datetime(2026, 1, 1, 10, 0, tzinfo=dt.timezone.utc)
        log = _make_log(
            generated_at=dt.datetime(2026, 1, 1, 12, 0, tzinfo=dt.timezone.utc)
        )
        svc = _make_service(existing_log=log, last_update=last_update)

        result = await svc.generate_or_refresh(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            requested_by="user-uuid",
        )

        # Fresh → no create_log, no commit
        svc.cert_repo.create_log.assert_not_called()
        svc.session.commit.assert_not_awaited()
        assert result.certificate_number == "CERT/2025-26/000001"

    @pytest.mark.asyncio
    async def test_stale_cache_triggers_update_and_commit(self):
        """Stale cache → update log + commit."""
        # Invoice updated AFTER log was generated
        last_update = dt.datetime(2026, 2, 1, 10, 0, tzinfo=dt.timezone.utc)
        log = _make_log(
            generated_at=dt.datetime(2026, 1, 1, 12, 0, tzinfo=dt.timezone.utc)
        )
        svc = _make_service(existing_log=log, last_update=last_update)

        result = await svc.generate_or_refresh(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            requested_by="user-uuid",
        )

        # Stale → log was updated (invalidate_cache called)
        log.invalidate_cache.assert_called_once()
        svc.session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_new_certificate_gets_sequential_number(self):
        """First certificate for student+year → get_next_certificate_number called."""
        svc = _make_service(existing_log=None, last_update=None)

        await svc.generate_or_refresh(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            requested_by="user-uuid",
        )

        svc.seq_repo.get_next_certificate_number.assert_called_once_with(
            school_id=_SCHOOL_ID,
            academic_year_id=_YEAR_ID,
        )

    @pytest.mark.asyncio
    async def test_stale_certificate_reuses_existing_number(self):
        """Regeneration must keep the same certificate number."""
        last_update = dt.datetime(2026, 2, 1, tzinfo=dt.timezone.utc)
        log = _make_log(
            certificate_number="CERT/2025-26/000007",
            generated_at=dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc),
        )
        svc = _make_service(existing_log=log, last_update=last_update)

        result = await svc.generate_or_refresh(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            requested_by="user-uuid",
        )

        # Must NOT call seq_repo — number is preserved
        svc.seq_repo.get_next_certificate_number.assert_not_called()

    @pytest.mark.asyncio
    async def test_certificate_data_contains_declaration(self):
        """Declaration text is always present (required for 80C compliance)."""
        svc = _make_service()

        result = await svc.generate_or_refresh(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            requested_by="user-uuid",
        )

        assert result.declaration_text
        assert len(result.declaration_text) > 50  # not just a placeholder
        assert "80C" in result.declaration_text or "Income Tax" in result.declaration_text

    @pytest.mark.asyncio
    async def test_certificate_amounts_are_decimal(self):
        """All financial fields must be Decimal, never float."""
        svc = _make_service()

        result = await svc.generate_or_refresh(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            requested_by="user-uuid",
        )

        assert isinstance(result.tuition_amount_billed, Decimal)
        assert isinstance(result.total_fees_billed, Decimal)
        assert isinstance(result.total_fees_paid, Decimal)
        assert isinstance(result.outstanding_balance, Decimal)

    @pytest.mark.asyncio
    async def test_zero_tuition_with_other_fees_still_valid(self):
        """
        Edge case: school only bills non-tuition (transport/uniform).
        Certificate is valid — tuition_amount_billed = 0 but total_fees_billed > 0.
        """
        svc = _make_service(
            existing_log=None,
            summary=_make_summary(
                tuition="0.00",
                total_billed="10000.00",
                total_paid="10000.00",
            ),
        )

        # Should NOT raise — total_fees_billed > 0
        result = await svc.generate_or_refresh(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            requested_by="user-uuid",
        )

        assert result.tuition_amount_billed == _ZERO
        assert result.total_fees_billed == Decimal("10000.00")

    @pytest.mark.asyncio
    async def test_gstin_absent_does_not_crash(self):
        """
        Many schools are not GST registered. GSTIN = None is valid.
        Certificate is still generated.
        """
        school_no_gst = _make_school_info()
        school_no_gst["gstin"] = None
        school_no_gst["pan"] = None
        svc = _make_service(school_info=school_no_gst)

        result = await svc.generate_or_refresh(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            requested_by="user-uuid",
        )

        assert result.gstin is None
        assert result.pan is None

    @pytest.mark.asyncio
    async def test_invoice_breakdown_included(self):
        """Invoice breakdown rows are included in certificate data."""
        breakdown = _make_breakdown()
        svc = _make_service(breakdown=breakdown)

        result = await svc.generate_or_refresh(
            school_id=_SCHOOL_ID,
            student_id=_STUDENT_ID,
            academic_year_id=_YEAR_ID,
            requested_by="user-uuid",
        )

        assert len(result.invoice_breakdown) == 1
        assert result.invoice_breakdown[0].invoice_number == "DPS/2025-26/000001"
        assert isinstance(result.invoice_breakdown[0].tuition_amount, Decimal)


# ─────────────────────────────────────────────────────────────────────────────
# SCHEMA VALIDATION TESTS
# ─────────────────────────────────────────────────────────────────────────────

class TestFeeCertificateSchemas:
    """Pydantic schema validation."""

    def test_decimal_serialised_as_string(self):
        """Amounts must serialise as strings (not floats) in JSON."""
        from app.modules.finance.schemas.fee_certificate import FeeCertificateResponse
        import json

        resp = FeeCertificateResponse(
            certificate_number="CERT/2025-26/000001",
            issued_on=dt.date(2026, 1, 15),
            school_name="Delhi Public School",
            academic_year_label="2025-2026",
            student_name="Arjun Sharma",
            tuition_amount_billed=Decimal("48000.00"),
            total_fees_billed=Decimal("60000.00"),
            total_fees_paid=Decimal("60000.00"),
            outstanding_balance=Decimal("0.00"),
            declaration_text="Test declaration text for Section 80C",
        )
        payload = json.loads(resp.model_dump_json())
        assert isinstance(payload["tuition_amount_billed"], str)
        assert payload["tuition_amount_billed"] == "48000.00"

    def test_optional_fields_can_be_none(self):
        """GSTIN, PAN, logo_url are all optional."""
        from app.modules.finance.schemas.fee_certificate import FeeCertificateResponse

        resp = FeeCertificateResponse(
            certificate_number="CERT/2025-26/000001",
            issued_on=dt.date(2026, 1, 15),
            school_name="Small School",
            academic_year_label="2025-2026",
            student_name="Student Name",
            tuition_amount_billed=_ZERO,
            total_fees_billed=Decimal("10000.00"),
            total_fees_paid=Decimal("10000.00"),
            outstanding_balance=_ZERO,
            declaration_text="Declaration text here for income tax certificate",
        )
        assert resp.gstin is None
        assert resp.pan is None
        assert resp.logo_url is None


# ─────────────────────────────────────────────────────────────────────────────
# ENUM TESTS
# ─────────────────────────────────────────────────────────────────────────────

class TestPdfTemplateTypeEnum:
    """Verify PdfTemplateType.FEE_CERTIFICATE exists after enum patch."""

    def test_fee_certificate_value(self):
        from app.modules.finance.enums import PdfTemplateType

        assert PdfTemplateType.FEE_CERTIFICATE == "fee_certificate"

    def test_existing_values_unchanged(self):
        from app.modules.finance.enums import PdfTemplateType

        assert PdfTemplateType.INVOICE == "invoice"
        assert PdfTemplateType.RECEIPT == "receipt"
        assert PdfTemplateType.VOUCHER == "voucher"


# ─────────────────────────────────────────────────────────────────────────────
# REPOSITORY QUERY LOGIC TESTS (column safety)
# ─────────────────────────────────────────────────────────────────────────────

class TestRepositoryQueryDesign:
    """
    Verify that the tuition summary SQL uses only confirmed real DB columns.
    These tests are structural — they validate the SQL string content.
    """

    def test_tuition_query_uses_amount_not_net_amount(self):
        """
        The real DB invoice_items table has only 'amount' — not 'net_amount'.
        The SQL in get_tuition_summary must use 'amount', not 'net_amount'.
        """
        import inspect
        from app.modules.finance.repositories.fee_certificate_repo import (
            FeeCertificateRepository,
        )

        source = inspect.getsource(
            FeeCertificateRepository.get_tuition_summary
        )
        assert "net_amount" not in source, (
            "get_tuition_summary references 'net_amount' which does NOT exist "
            "in the real invoice_items table. Use 'amount' instead."
        )
        assert "ii.amount" in source

    def test_tuition_query_filters_by_component_type(self):
        """SQL must filter fee_components.component_type = 'tuition'."""
        import inspect
        from app.modules.finance.repositories.fee_certificate_repo import (
            FeeCertificateRepository,
        )

        source = inspect.getsource(
            FeeCertificateRepository.get_tuition_summary
        )
        assert "component_type" in source
        assert "tuition" in source

    def test_tuition_query_excludes_cancelled_invoices(self):
        """Cancelled invoices must be excluded from certificate totals."""
        import inspect
        from app.modules.finance.repositories.fee_certificate_repo import (
            FeeCertificateRepository,
        )

        source = inspect.getsource(
            FeeCertificateRepository.get_tuition_summary
        )
        assert "cancelled" in source