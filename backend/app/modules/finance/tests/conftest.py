"""
Finance Module — Pytest Fixtures & Factories

Mirrors the HR module conftest pattern exactly:
  - Environment bootstrap (before any app import)
  - Fully mocked AsyncSession
  - current_user builders
  - ORM object factories (_Attr bags) for every finance entity
  - mock_execute_result helper
"""

from __future__ import annotations

import datetime as dt
import os
from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest

# ======================================================================
# 0.  Environment variables — MUST be set before any app import
# ======================================================================

os.environ.setdefault("SUPABASE_URL", "https://test.supabase.co")
os.environ.setdefault(
    "SUPABASE_JWT_SECRET",
    "test-jwt-secret-minimum-32-chars-long-xxx",
)
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/test_finance",
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6380/0")
os.environ.setdefault(
    "ENCRYPTION_KEY", "MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTI="
)
os.environ.setdefault("HMAC_SIGNING_SECRET", "test-hmac-secret-32-chars-xxxxx")
os.environ.setdefault("ENVIRONMENT", "test")
os.environ.setdefault("GEMINI_API_KEY", "test-gemini-key")
os.environ.setdefault("SUPABASE_ANON_KEY", "test-anon-key")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")


# ======================================================================
# 1.  MOCK INFRASTRUCTURE
# ======================================================================


@pytest.fixture()
def mock_session() -> AsyncMock:
    """Fully mocked ``AsyncSession``."""
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()
    session.add_all = AsyncMock()
    session.delete = AsyncMock()
    session.merge = AsyncMock()
    session.get = AsyncMock(return_value=None)

    # Default execute → empty result
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_result.scalars.return_value.first.return_value = None
    mock_result.scalars.return_value.unique.return_value.all.return_value = []
    mock_result.scalar_one_or_none.return_value = None
    mock_result.scalar_one.return_value = 0
    mock_result.scalar.return_value = 0
    mock_result.rowcount = 0
    mock_result.mappings.return_value.all.return_value = []
    mock_result.mappings.return_value.first.return_value = None
    mock_result.mappings.return_value.one_or_none.return_value = None
    mock_result.fetchall.return_value = []
    mock_result.all.return_value = []
    mock_result.one_or_none.return_value = None
    mock_result.one.return_value = MagicMock(
        total_expected=Decimal("0"),
        total_collected=Decimal("0"),
        total_outstanding=Decimal("0"),
        invoice_count=0,
        overdue_count=0,
        pending_payment_count=0,
    )
    session.execute = AsyncMock(return_value=mock_result)

    return session


# ======================================================================
# 2.  USER CONTEXT FACTORIES
# ======================================================================


def make_user(
    *,
    user_id: str | None = None,
    school_id: int = 42,
    role: str = "admin",
    email: str = "admin@school.com",
    is_active: bool = True,
) -> dict[str, Any]:
    """Build a ``current_user`` dict."""
    return {
        "user_id": user_id or str(uuid4()),
        "email": email,
        "school_id": school_id,
        "role": role,
        "is_active": is_active,
    }


@pytest.fixture()
def admin_user() -> dict[str, Any]:
    return make_user(role="admin", school_id=42)


@pytest.fixture()
def accountant_user() -> dict[str, Any]:
    return make_user(role="accountant", school_id=42, email="accountant@school.com")


@pytest.fixture()
def principal_user() -> dict[str, Any]:
    return make_user(role="principal", school_id=42, email="principal@school.com")


@pytest.fixture()
def other_school_user() -> dict[str, Any]:
    return make_user(role="admin", school_id=999, email="other@school.com")


# ======================================================================
# 3.  Lightweight attribute-bag (mirrors HR _Attr)
# ======================================================================


class _Attr:
    """Lightweight attribute-bag that behaves like an ORM instance."""

    def __init__(self, **kwargs: Any) -> None:
        for k, v in kwargs.items():
            setattr(self, k, v)

    def __repr__(self) -> str:
        cls = type(self).__name__
        pairs = ", ".join(f"{k}={v!r}" for k, v in self.__dict__.items())
        return f"{cls}({pairs})"

    def invalidate_pdf_cache(self) -> None:
        """Stub for Invoice.invalidate_pdf_cache()."""
        self.pdf_r2_key = None
        self.pdf_generated_at = None


# ======================================================================
# 4.  FEE STRUCTURE FACTORIES
# ======================================================================


def make_fee_component(
    *,
    id: int = 1,
    school_id: int = 42,
    name: str = "Tuition Fee",
    component_type: str = "tuition",
    frequency: str = "per_term",
    gst_rate: Decimal = Decimal("0.00"),
    gst_type: str = "none",
    is_active: bool = True,
    is_mandatory: bool = True,
    is_zone_priced: bool = False,
    is_tally_reportable: bool = True,
    base_amount: Decimal = Decimal("5000.00"),
    display_order: int = 0,
    tally_ledger_name: str | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        name=name,
        component_type=component_type,
        frequency=frequency,
        gst_rate=gst_rate,
        gst_type=gst_type,
        is_active=is_active,
        is_mandatory=is_mandatory,
        is_zone_priced=is_zone_priced,
        is_tally_reportable=is_tally_reportable,
        base_amount=base_amount,
        display_order=display_order,
        tally_ledger_name=tally_ledger_name,
    )


def make_transport_component(
    *,
    id: int = 2,
    school_id: int = 42,
    name: str = "Transport Fee",
    is_zone_priced: bool = True,
) -> _Attr:
    return make_fee_component(
        id=id,
        school_id=school_id,
        name=name,
        component_type="transport",
        is_zone_priced=is_zone_priced,
    )


def make_fee_term(
    *,
    id: int = 1,
    school_id: int = 42,
    academic_year_id: int = 1,
    name: str = "Term 1",
    term_number: int = 1,
    due_date: dt.date | None = None,
    is_active: bool = True,
    grace_days: int = 0,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        academic_year_id=academic_year_id,
        name=name,
        term_number=term_number,
        due_date=due_date or dt.date(2026, 4, 30),
        is_active=is_active,
        grace_days=grace_days,
    )


def make_fee_template(
    *,
    id: int = 1,
    school_id: int = 42,
    academic_year_id: int = 1,
    name: str = "Class 5 Boys 2025-26",
    total_amount: Decimal = Decimal("15000.00"),
    is_active: bool = True,
    template_components: list | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        academic_year_id=academic_year_id,
        name=name,
        total_amount=total_amount,
        is_active=is_active,
        template_components=template_components or [],
    )


def make_fee_template_component(
    *,
    id: int = 1,
    template_id: int = 1,
    component_id: int = 1,
    amount: Decimal = Decimal("5000.00"),
    gst_rate_override: Decimal | None = None,
    is_tax_inclusive: bool = False,
    applicable_terms: list[int] | None = None,
    display_order: int = 0,
    component: _Attr | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        template_id=template_id,
        component_id=component_id,
        amount=amount,
        gst_rate_override=gst_rate_override,
        is_tax_inclusive=is_tax_inclusive,
        applicable_terms=applicable_terms,
        display_order=display_order,
        component=component or make_fee_component(id=component_id),
    )


def make_class_fee_assignment(
    *,
    id: int = 1,
    school_id: int = 42,
    class_id: int = 10,
    template_id: int = 1,
    academic_year_id: int = 1,
    segment: str = "all",
    is_active: bool = True,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        class_id=class_id,
        template_id=template_id,
        academic_year_id=academic_year_id,
        segment=segment,
        is_active=is_active,
    )


def make_fee_payment_policy(
    *,
    id: int = 1,
    school_id: int = 42,
    academic_year_id: int = 1,
    payment_mode: str = "term_based",
    allow_partial_payment: bool = False,
    late_fee_type: str = "flat_per_day",
    late_fee_value: Decimal = Decimal("10.00"),
    late_fee_grace_days: int = 0,
    late_fee_max_cap: Decimal | None = None,
    is_active: bool = True,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        academic_year_id=academic_year_id,
        payment_mode=payment_mode,
        allow_partial_payment=allow_partial_payment,
        late_fee_type=late_fee_type,
        late_fee_value=late_fee_value,
        late_fee_grace_days=late_fee_grace_days,
        late_fee_max_cap=late_fee_max_cap,
        is_active=is_active,
    )


# ======================================================================
# 5.  INVOICE FACTORIES
# ======================================================================


def make_invoice(
    *,
    id: int = 1,
    school_id: int = 42,
    student_id: int = 100,
    academic_year_id: int = 1,
    fee_term_id: int = 1,
    invoice_number: str = "DPS/2025-26/000001",
    status: str = "issued",
    total_amount: Decimal = Decimal("15000.00"),
    amount_paid: Decimal = Decimal("0.00"),
    balance_due: Decimal = Decimal("15000.00"),
    discount_total: Decimal = Decimal("0.00"),
    tax_total: Decimal = Decimal("0.00"),
    late_fee_applied: Decimal = Decimal("0.00"),
    subtotal: Decimal = Decimal("15000.00"),
    due_date: dt.date | None = None,
    pdf_r2_key: str | None = None,
    idempotency_key: str | None = None,
    gateway_order_id: str | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        student_id=student_id,
        academic_year_id=academic_year_id,
        fee_term_id=fee_term_id,
        invoice_number=invoice_number,
        status=status,
        total_amount=total_amount,
        amount_paid=amount_paid,
        balance_due=balance_due,
        discount_total=discount_total,
        tax_total=tax_total,
        late_fee_applied=late_fee_applied,
        subtotal=subtotal,
        due_date=due_date or dt.date(2026, 4, 30),
        pdf_r2_key=pdf_r2_key,
        idempotency_key=idempotency_key or f"42:{student_id}:{fee_term_id}",
        gateway_order_id=gateway_order_id,
        items=[],
        notes=None,
    )


def make_invoice_item(
    *,
    id: int = 1,
    invoice_id: int = 1,
    component_id: int = 1,
    description: str = "Tuition Fee",
    base_amount: Decimal = Decimal("5000.00"),
    gst_rate: Decimal = Decimal("0.00"),
    gst_amount: Decimal = Decimal("0.00"),
    total_amount: Decimal = Decimal("5000.00"),
    discount_amount: Decimal = Decimal("0.00"),
    net_amount: Decimal = Decimal("5000.00"),
) -> _Attr:
    return _Attr(
        id=id,
        invoice_id=invoice_id,
        component_id=component_id,
        description=description,
        base_amount=base_amount,
        gst_rate=gst_rate,
        gst_amount=gst_amount,
        total_amount=total_amount,
        discount_amount=discount_amount,
        net_amount=net_amount,
    )


# ======================================================================
# 6.  PAYMENT FACTORIES
# ======================================================================


def make_payment(
    *,
    id: int = 1,
    school_id: int = 42,
    student_id: int = 100,
    amount: Decimal = Decimal("15000.00"),
    status: str = "completed",
    payment_date: dt.date | None = None,
    method: str = "cash",
    payment_channel: str = "cash_at_school",
    is_offline: bool = True,
    receipt_number: str | None = None,
    gateway_payment_id: str | None = None,
    gateway_order_id: str | None = None,
    allocations: list | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        student_id=student_id,
        amount=amount,
        status=status,
        payment_date=payment_date or dt.date.today(),
        method=method,
        payment_channel=payment_channel,
        is_offline=is_offline,
        receipt_number=receipt_number,
        gateway_payment_id=gateway_payment_id,
        gateway_order_id=gateway_order_id,
        allocations=allocations or [],
    )


def make_payment_allocation(
    *,
    id: int = 1,
    payment_id: int = 1,
    invoice_id: int = 1,
    amount_allocated: Decimal = Decimal("15000.00"),
    component_id: int | None = None,
    school_id: int = 42,
) -> _Attr:
    return _Attr(
        id=id,
        payment_id=payment_id,
        invoice_id=invoice_id,
        amount_allocated=amount_allocated,
        component_id=component_id,
        school_id=school_id,
    )


def make_receipt_book_sequence(
    *,
    id: int = 1,
    school_id: int = 42,
    academic_year_id: int = 1,
    prefix: str = "RCP",
    last_sequence: int = 46,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        academic_year_id=academic_year_id,
        prefix=prefix,
        last_sequence=last_sequence,
    )


# ======================================================================
# 7.  DISCOUNT FACTORIES
# ======================================================================


def make_discount(
    *,
    id: int = 1,
    school_id: int = 42,
    name: str = "Sibling Discount",
    type: str = "percentage",
    value: Decimal = Decimal("10.00"),
    scope: str = "template",
    component_id: int | None = None,
    is_active: bool = True,
    applicable_months: list[int] | None = None,
    applicable_terms: list[int] | None = None,
    max_discount_amount: Decimal | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        name=name,
        type=type,
        value=value,
        scope=scope,
        component_id=component_id,
        is_active=is_active,
        applicable_months=applicable_months,
        applicable_terms=applicable_terms,
        max_discount_amount=max_discount_amount,
    )


def make_student_fee_discount(
    *,
    id: int = 1,
    student_id: int = 100,
    discount_id: int = 1,
    school_id: int = 42,
    academic_year_id: int = 1,
    is_active: bool = True,
    amount_deducted: Decimal | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        student_id=student_id,
        discount_id=discount_id,
        school_id=school_id,
        academic_year_id=academic_year_id,
        is_active=is_active,
        amount_deducted=amount_deducted,
    )


def make_student_fee_override(
    *,
    id: int = 1,
    student_id: int = 100,
    school_id: int = 42,
    academic_year_id: int = 1,
    component_id: int = 1,
    override_type: str = "remove",
    override_amount: Decimal | None = None,
    is_active: bool = True,
) -> _Attr:
    return _Attr(
        id=id,
        student_id=student_id,
        school_id=school_id,
        academic_year_id=academic_year_id,
        component_id=component_id,
        override_type=override_type,
        override_amount=override_amount,
        is_active=is_active,
    )


# ======================================================================
# 8.  LATE FEE FACTORIES
# ======================================================================


def make_late_fee_log(
    *,
    id: int = 1,
    school_id: int = 42,
    invoice_id: int = 1,
    student_id: int = 100,
    academic_year_id: int = 1,
    late_fee_amount: Decimal = Decimal("100.00"),
    computed_date: dt.date | None = None,
    days_overdue: int = 10,
    status: str = "pending",
    applied_by: str | None = None,
    waived_by: str | None = None,
    waive_reason: str | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        invoice_id=invoice_id,
        student_id=student_id,
        academic_year_id=academic_year_id,
        late_fee_amount=late_fee_amount,
        computed_date=computed_date or dt.date.today(),
        days_overdue=days_overdue,
        status=status,
        applied_by=applied_by,
        waived_by=waived_by,
        waive_reason=waive_reason,
    )


# ======================================================================
# 9.  TRANSPORT ZONE FACTORIES
# ======================================================================


def make_transport_zone(
    *,
    id: int = 1,
    school_id: int = 42,
    academic_year_id: int = 1,
    zone_name: str = "Zone A",
    amount: Decimal = Decimal("1200.00"),
    is_active: bool = True,
    display_order: int = 0,
    description: str | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        academic_year_id=academic_year_id,
        zone_name=zone_name,
        amount=amount,
        is_active=is_active,
        display_order=display_order,
        description=description,
    )


def make_zone_log(
    *,
    id: int = 1,
    school_id: int = 42,
    student_id: int = 100,
    academic_year_id: int = 1,
    old_zone_id: int | None = None,
    new_zone_id: int = 2,
    old_stop_id: int | None = None,
    new_stop_id: int | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        student_id=student_id,
        academic_year_id=academic_year_id,
        old_zone_id=old_zone_id,
        new_zone_id=new_zone_id,
        old_stop_id=old_stop_id,
        new_stop_id=new_stop_id,
    )


# ======================================================================
# 10. VOUCHER FACTORIES
# ======================================================================


def make_expense_category(
    *,
    id: int = 1,
    school_id: int = 42,
    name: str = "Transport",
    is_active: bool = True,
    tally_ledger_name: str | None = "Transport Expenses",
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        name=name,
        is_active=is_active,
        tally_ledger_name=tally_ledger_name,
    )


def make_expense_voucher(
    *,
    id: int = 1,
    school_id: int = 42,
    academic_year_id: int = 1,
    voucher_number: str = "EXP/2025-26/000001",
    title: str = "Bus fuel",
    amount: Decimal = Decimal("5000.00"),
    category_id: int = 1,
    status: str = "pending",
    payment_method: str = "cash",
    payment_date: dt.date | None = None,
    created_by: str | None = None,
    approved_by: str | None = None,
    approved_at: dt.datetime | None = None,
    approval_notes: str | None = None,
    is_tally_reportable: bool = True,
    receipt_r2_key: str | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        academic_year_id=academic_year_id,
        voucher_number=voucher_number,
        title=title,
        amount=amount,
        category_id=category_id,
        status=status,
        payment_method=payment_method,
        payment_date=payment_date or dt.date.today(),
        created_by=created_by or str(uuid4()),
        approved_by=approved_by,
        approved_at=approved_at,
        approval_notes=approval_notes,
        is_tally_reportable=is_tally_reportable,
        receipt_r2_key=receipt_r2_key,
    )


# ======================================================================
# 11. TALLY FACTORIES
# ======================================================================


def make_tally_mapping(
    *,
    id: int = 1,
    school_id: int = 42,
    component_id: int | None = 1,
    voucher_type: str = "receipt",
    tally_ledger: str = "Tuition Fee Income",
    tally_group: str | None = None,
    is_active: bool = True,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        component_id=component_id,
        voucher_type=voucher_type,
        tally_ledger=tally_ledger,
        tally_group=tally_group,
        is_active=is_active,
    )


# ======================================================================
# 12. ASYNC RESULT BUILDER (mirrors HR mock_execute_result)
# ======================================================================


def mock_execute_result(
    *,
    scalars_all: list | None = None,
    scalars_first: Any = None,
    scalars_unique_all: list | None = None,
    scalar_one_or_none: Any = None,
    scalar_one: Any = None,
    scalar: Any = 0,
    rowcount: int = 0,
    mappings_all: list | None = None,
    mappings_one_or_none: Any = None,
    fetchall: list | None = None,
) -> MagicMock:
    """Build a ``session.execute()`` return value."""
    result = MagicMock()
    result.scalars.return_value.all.return_value = scalars_all or []
    result.scalars.return_value.first.return_value = scalars_first
    result.scalars.return_value.unique.return_value.all.return_value = (
        scalars_unique_all or []
    )
    result.scalar_one_or_none.return_value = scalar_one_or_none
    result.scalar_one.return_value = (
        scalar_one if scalar_one is not None else scalar
    )
    result.scalar.return_value = scalar
    result.rowcount = rowcount
    result.mappings.return_value.all.return_value = mappings_all or []
    result.mappings.return_value.first.return_value = scalars_first
    result.mappings.return_value.one_or_none.return_value = mappings_one_or_none
    result.fetchall.return_value = fetchall or []
    result.all.return_value = mappings_all or []
    return result