
"""
Finance Module — Discount & Override Models

Tables:
    discounts               — Discount definitions (percentage or flat, template or component scope)
    student_fee_discounts   — Assigns a discount to a specific student for an academic year
    student_fee_overrides   — Per-student component overrides (remove or amount_override)

Design notes:
    - Discounts can be scoped to the entire template/invoice OR to a single component.
    - applicable_months: list of month numbers (1=Jan…12=Dec) for time-bounded concessions.
      e.g. [4,5,6,7] = April through July concession only.
    - applicable_terms: list of fee_term IDs. NULL = all terms.
    - StudentFeeOverride.override_type:
        'remove'          → component excluded from all invoices this year
        'amount_override' → component billed at override_amount instead of template amount
    - The DB CHECK constraint enforces:
        remove          → override_amount must be NULL
        amount_override → override_amount must be set (>= 0 allowed; 0 = full waiver)
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    Column,
    Date,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, relationship

from app.db.base import Base
from app.core.mixins import SchoolIsolatedMixin, TimestampMixin
if TYPE_CHECKING:
    from app.modules.finance.models.fee_structure import FeeComponent
    from app.modules.finance.models.invoice import Invoice


# ──────────────────────────────────────────────────────────────────────────────
# ENUMs (already exist in DB — create_type=False)
# ──────────────────────────────────────────────────────────────────────────────

_FEE_DISCOUNT_SCOPE = Enum(
    "template", "component",
    name="fee_discount_scope",
    create_type=False,
)

_FEE_OVERRIDE_TYPE = Enum(
    "remove", "amount_override",
    name="fee_override_type",
    create_type=False,
)


# ──────────────────────────────────────────────────────────────────────────────
# Discount
# ──────────────────────────────────────────────────────────────────────────────

class Discount(Base, SchoolIsolatedMixin, TimestampMixin):
    """
    A reusable discount definition that can be assigned to students.

    Two axes of configuration:
    1. Type: percentage (e.g. 10% off) or flat (e.g. ₹500 off)
    2. Scope: template (applied to invoice total) or component (applied to one component)

    Time-bounding:
        applicable_months — restrict to specific calendar months
        applicable_terms  — restrict to specific fee_term IDs

    Both can be NULL (no restriction).

    Examples:
        Staff child discount:    type=percentage, value=10, scope=template
        Fatherless concession:   type=flat, value=X, scope=component,
                                 component_id=tuition_component_id,
                                 applicable_months=[4,5,6,7]
        Sibling discount:        type=percentage, value=5, scope=template
    """

    __tablename__ = "discounts"

    id: int = Column(Integer, primary_key=True, autoincrement=True)

    name: str = Column(String(100), nullable=False)
    description: str | None = Column(Text, nullable=True)

    # discount type (existing base schema column — kept as VARCHAR for compat)
    type: str = Column(
        String(20),
        nullable=True,
        comment="'percentage' or 'flat'",
    )
    value: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        comment="10.00 = 10% (if type=percentage) or ₹10.00 (if type=flat)",
    )

    is_active: bool = Column(Boolean, nullable=False, server_default="true")

    # Legacy JSONB rules column (kept for compat; new logic uses explicit columns)
    # Mapped as Text to avoid JSON round-trip overhead; service layer parses if needed
    rules: str | None = Column(
        "rules",
        __import__("sqlalchemy").JSON,
        nullable=True,
        server_default="{}",
    )

    # Scope (added by migration 110000)
    scope: str = Column(
        _FEE_DISCOUNT_SCOPE,
        nullable=False,
        server_default="template",
        comment="template=applied to invoice total, component=applied to one component line",
    )
    component_id: int | None = Column(
        Integer,
        ForeignKey("fee_components.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Required when scope='component'. Must be NULL when scope='template'.",
    )

    # Time-bounding (added by migration 110000)
    applicable_months: list[int] | None = Column(
        ARRAY(Integer),
        nullable=True,
        comment="Month numbers (1=Jan…12=Dec) this discount is valid in. NULL=all months.",
    )
    applicable_terms: list[int] | None = Column(
        ARRAY(Integer),
        nullable=True,
        comment="fee_term IDs this discount applies to. NULL=all terms.",
    )
    max_discount_amount: Decimal | None = Column(
        Numeric(10, 2),
        nullable=True,
        comment="Hard rupee cap on the computed discount amount. NULL=no cap.",
    )

    created_by: UUID | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    # ── Relationships ──────────────────────────────────────────────────────
    component: Mapped[FeeComponent | None] = relationship(
        "FeeComponent",
        lazy="select",
        foreign_keys=[component_id],
    )
    student_discounts: Mapped[list[StudentFeeDiscount]] = relationship(
        "StudentFeeDiscount",
        back_populates="discount",
        lazy="select",
    )

    @property
    def is_percentage(self) -> bool:
        return self.type == "percentage"

    @property
    def is_component_scoped(self) -> bool:
        return self.scope == "component"

    def compute_discount_amount(self, base_amount: Decimal) -> Decimal:
        """
        Compute the raw discount amount for a given base.

        The caller is responsible for applying max_discount_amount cap.

        Args:
            base_amount: The amount to apply the discount to.

        Returns:
            Discount amount in rupees (not yet capped).
        """
        if self.type == "percentage":
            return (base_amount * self.value / Decimal("100")).quantize(Decimal("0.01"))
        return self.value  # flat

    def __repr__(self) -> str:
        return (
            f"<Discount id={self.id} name={self.name!r} "
            f"type={self.type!r} scope={self.scope!r} school={self.school_id}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# StudentFeeDiscount
# ──────────────────────────────────────────────────────────────────────────────

class StudentFeeDiscount(Base):
    """
    Assigns a Discount to a specific student for an academic year.

    When invoice_id is set, the discount has been applied and
    amount_deducted records the exact rupees deducted at that time.
    The stored amount prevents re-calculation if discount rules change later.

    component_id mirrors the discount.component_id at assignment time
    (denormalised for fast invoice generation queries).
    """

    __tablename__ = "student_fee_discounts"

    id: int = Column(Integer, primary_key=True, autoincrement=True)

    student_id: int = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    discount_id: int = Column(
        Integer,
        ForeignKey("discounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    academic_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    reason: str | None = Column(Text, nullable=True)
    approved_by: UUID | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    # Added by migration 110000
    component_id: int | None = Column(
        Integer,
        ForeignKey("fee_components.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Denormalised from discount.component_id at assignment. NULL = template-scope discount.",
    )
    invoice_id: int | None = Column(
        BigInteger,
        ForeignKey("invoices.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Set when this discount has been applied to a specific invoice.",
    )
    amount_deducted: Decimal | None = Column(
        Numeric(10, 2),
        nullable=True,
        comment="Rupees actually deducted at invoice generation. Stored to prevent recalculation drift.",
    )
    valid_from: dt.date | None = Column(Date, nullable=True)
    valid_to: dt.date | None = Column(Date, nullable=True)

    created_at: dt.datetime = Column(
        "created_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default=__import__("sqlalchemy").func.now(),
    )

    # ── Relationships ──────────────────────────────────────────────────────
    discount: Mapped[Discount] = relationship(
        "Discount",
        back_populates="student_discounts",
        lazy="selectin",
    )
    invoice: Mapped[Invoice | None] = relationship(
        "Invoice",
        lazy="select",
        foreign_keys=[invoice_id],
    )

    def __repr__(self) -> str:
        return (
            f"<StudentFeeDiscount id={self.id} student={self.student_id} "
            f"discount={self.discount_id} year={self.academic_year_id}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# StudentFeeOverride
# ──────────────────────────────────────────────────────────────────────────────

class StudentFeeOverride(Base, SchoolIsolatedMixin):
    """
    Per-student fee component override for an academic year.

    Two types:
        'remove'          — Exclude this component from all invoices this year.
                            Example: student doesn't use school transport.
        'amount_override' — Charge override_amount instead of template amount.
                            Example: student in Zone B pays ₹800 (not ₹1,200).
                            override_amount = 0 is valid (means charge ₹0).

    DB CHECK enforces consistency:
        remove          → override_amount IS NULL
        amount_override → override_amount IS NOT NULL AND override_amount >= 0

    Unique constraint: (student_id, academic_year_id, component_id)
    — one override per component per student per year.

    Override is permanent for the year unless admin sets is_active = False.
    """

    __tablename__ = "student_fee_overrides"

    __table_args__ = (
        UniqueConstraint(
            "student_id", "academic_year_id", "component_id",
            name="uq_student_fee_override",
        ),
    )

    id: int = Column(Integer, primary_key=True, autoincrement=True)

    student_id: int = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    academic_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    component_id: int = Column(
        Integer,
        ForeignKey("fee_components.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    override_type: str = Column(
        _FEE_OVERRIDE_TYPE,
        nullable=False,
        server_default="remove",
        comment="'remove' = exclude component. 'amount_override' = charge override_amount instead.",
    )
    override_amount: Decimal | None = Column(
        Numeric(12, 2),
        nullable=True,
        comment=(
            "Required when override_type='amount_override'. "
            "NULL when override_type='remove'. "
            "0.00 is valid (means charge ₹0 = full waiver without a discount record)."
        ),
    )

    reason: str | None = Column(Text, nullable=True)
    approved_by: UUID | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    effective_from: dt.date = Column(
        Date,
        nullable=False,
        server_default=__import__("sqlalchemy").func.current_date(),
    )
    effective_to: dt.date | None = Column(
        Date,
        nullable=True,
        comment="NULL = persists for entire academic year.",
    )
    is_active: bool = Column(Boolean, nullable=False, server_default="true")
    created_by: UUID | None = Column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: dt.datetime = Column(
        "created_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default=__import__("sqlalchemy").func.now(),
    )

    # ── Relationships ──────────────────────────────────────────────────────
    component: Mapped[FeeComponent] = relationship(
        "FeeComponent",
        lazy="selectin",
        foreign_keys=[component_id],
    )

    # ── Properties ────────────────────────────────────────────────────────
    @property
    def is_removal(self) -> bool:
        return self.override_type == "remove"

    @property
    def is_amount_override(self) -> bool:
        return self.override_type == "amount_override"

    def is_effective_on(self, check_date: dt.date) -> bool:
        """
        Return True if this override is in effect on the given date.

        Checks both is_active flag and effective_from/effective_to range.
        """
        if not self.is_active:
            return False
        if check_date < self.effective_from:
            return False
        if self.effective_to is not None and check_date > self.effective_to:
            return False
        return True

    def __repr__(self) -> str:
        return (
            f"<StudentFeeOverride id={self.id} student={self.student_id} "
            f"component={self.component_id} type={self.override_type!r} "
            f"active={self.is_active}>"
        )