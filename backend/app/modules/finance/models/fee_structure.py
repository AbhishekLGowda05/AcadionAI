"""
Finance Module — Fee Structure Models

Tables:
    fee_components          — Atomic fee items (tuition, transport, uniform, etc.)
    fee_terms               — Billing periods within an academic year
    fee_templates           — Named collections of components with amounts
    fee_template_components — Many-to-many: templates ↔ components with per-line config
    class_fee_assignments   — Maps templates to classes + student segment (boys/girls/all)
    fee_payment_policies    — School-level collection policy (mode, late fees, partials)

Design notes:
    - All ENUM columns use create_type=False because the ENUM types were created
      by migration 20260315090000 and already exist in PostgreSQL.
    - school_id is provided by SchoolIsolatedMixin on tables that are tenant-scoped.
    - TimestampMixin provides created_at + updated_at; fee_terms and fee_template_components
      do NOT use it because the DB tables have no updated_at column.
    - Relationships are defined with lazy="select" (explicit query) except where
      items are always needed together (e.g. FeeTemplate → FeeTemplateComponent).
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    ARRAY,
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
from sqlalchemy.orm import Mapped, relationship
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from app.db.base import Base
from app.core.mixins import SchoolIsolatedMixin, TimestampMixin
if TYPE_CHECKING:
    from app.modules.finance.models.discount import Discount, StudentFeeOverride
    from app.modules.finance.models.invoice import Invoice, InvoicePdfTemplate
    from app.modules.finance.models.payment import PaymentAllocation
    from app.modules.finance.models.transport_zone import TransportFeeZone
    from app.modules.finance.models.tally import TallyLedgerMapping


# ──────────────────────────────────────────────────────────────────────────────
# ENUM helpers
# All ENUM types already exist in PostgreSQL (migration 090000).
# create_type=False tells SQLAlchemy NOT to issue CREATE TYPE.
# ──────────────────────────────────────────────────────────────────────────────

_FEE_COMPONENT_FREQUENCY = Enum(
    "per_term", "annual", "one_time",
    name="fee_component_frequency",
    create_type=False,
)

_FEE_GST_TYPE = Enum(
    "none", "cgst_sgst", "igst",
    name="fee_gst_type",
    create_type=False,
)

_FEE_PAYMENT_MODE = Enum(
    "term_based", "annual_upfront", "flexible",
    name="fee_payment_mode",
    create_type=False,
)

_FEE_LATE_FEE_TYPE = Enum(
    "flat_per_day", "pct_per_month", "none",
    name="fee_late_fee_type",
    create_type=False,
)

_FEE_PARTIAL_ALLOCATION_METHOD = Enum(
    "school_choice", "fifo_priority", "pro_rata",
    name="fee_partial_allocation_method",
    create_type=False,
)

_CLASS_FEE_SEGMENT = Enum(
    "all", "boys", "girls", "hosteller", "day_scholar", "other",
    name="class_fee_segment",
    create_type=False,
)


# ──────────────────────────────────────────────────────────────────────────────
# FeeComponent
# ──────────────────────────────────────────────────────────────────────────────

class FeeComponent(Base, SchoolIsolatedMixin, TimestampMixin):
    """
    Atomic fee item that schools charge students.

    Examples: Tuition Fee, Transport Fee, Uniform Fee (Boys),
    Computer Lab Fee, Library Fee, Admission/Maintenance Fee.

    Key fields:
        frequency       — per_term (every term), annual (term 1 only),
                          one_time (once ever, e.g. registration)
        is_zone_priced  — When True, invoice generation resolves this
                          component's amount from the student's transport
                          stop → fee zone instead of the template amount.
                          Only valid for transport-type components.
        is_tally_reportable — When False, excluded from Tally CSV/XML
                          exports (e.g. internal uniform/book sales).
    """

    __tablename__ = "fee_components"

    id: int = Column(Integer, primary_key=True, autoincrement=True)

    name: str = Column(String(100), nullable=False)
    description: str | None = Column(Text, nullable=True)

    # Legacy fields kept for backward compat with base schema
    is_recurring: bool = Column(Boolean, nullable=False, server_default="true")
    is_refundable: bool = Column(Boolean, nullable=False, server_default="false")
    is_active: bool = Column(Boolean, nullable=False, server_default="true")
    is_mandatory: bool = Column(Boolean, nullable=False, server_default="true")
    component_type: str = Column(
        String(50),
        nullable=False,
        server_default="tuition",
        comment="e.g. tuition, transport, uniform, library, lab, other",
    )
    base_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Reference base amount; actual amount set per template component",
    )
    hsn_sac_code: str | None = Column(String(20), nullable=True)

    # GST fields (added by migration 100000)
    gst_rate: Decimal = Column(
        Numeric(5, 2),
        nullable=False,
        server_default="0.00",
        comment="0.00 = exempt. 5.00, 12.00, 18.00 = standard taxable rates. Max 28.00.",
    )
    gst_type: str = Column(
        _FEE_GST_TYPE,
        nullable=False,
        server_default="none",
        comment="none=exempt, cgst_sgst=intra-state, igst=inter-state",
    )

    # Billing frequency (added by migration 100000)
    frequency: str = Column(
        _FEE_COMPONENT_FREQUENCY,
        nullable=False,
        server_default="per_term",
        comment="per_term=every term, annual=term1 only, one_time=once ever per student",
    )

    # Tally integration (added by migration 100000)
    is_tally_reportable: bool = Column(
        Boolean,
        nullable=False,
        server_default="true",
        comment="False = excluded from Tally CSV/XML exports",
    )
    tally_ledger_name: str | None = Column(
        String(100),
        nullable=True,
        comment="Exact ledger name as configured in school's Tally company",
    )
    display_order: int = Column(
        Integer,
        nullable=False,
        server_default="0",
        comment="Order on invoice; lower = appears first",
    )

    # Transport zone pricing (added by migration 100000)
    is_zone_priced: bool = Column(
        Boolean,
        nullable=False,
        server_default="false",
        comment=(
            "When True, invoice generation resolves amount from student's transport zone "
            "instead of template amount. Only valid for component_type='transport'."
        ),
    )

    # ── Relationships ──────────────────────────────────────────────────────
    template_components: Mapped[list[FeeTemplateComponent]] = relationship(
        "FeeTemplateComponent",
        back_populates="component",
        lazy="select",
        cascade="all, delete-orphan",
    )
    tally_mappings: Mapped[list[TallyLedgerMapping]] = relationship(
        "TallyLedgerMapping",
        back_populates="component",
        lazy="select",
    )

    # ── Properties ────────────────────────────────────────────────────────
    @property
    def is_gst_applicable(self) -> bool:
        """True when this component attracts GST (rate > 0 and type != none)."""
        return self.gst_type != "none" and self.gst_rate > 0

    @property
    def is_annual(self) -> bool:
        """True when this component is billed only in Term 1 each year."""
        return self.frequency == "annual"

    def __repr__(self) -> str:
        return (
            f"<FeeComponent id={self.id} name={self.name!r} "
            f"school_id={self.school_id} frequency={self.frequency}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# FeeTerm
# ──────────────────────────────────────────────────────────────────────────────

class FeeTerm(Base, SchoolIsolatedMixin):
    """
    A billing period within an academic year.

    Examples: Term 1 (April–June), Term 2 (July–September),
    Q3 (October–December), Q4 (January–March).

    term_number determines ordering and is used to identify Term 1
    when restricting annual-frequency components.

    Note: No TimestampMixin — the DB table has no updated_at column.
    created_at only.
    """

    __tablename__ = "fee_terms"

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    academic_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: str = Column(String(50), nullable=False, comment="e.g. 'Term 1', 'Q2', 'Annual'")
    due_date: dt.date = Column(Date, nullable=False, comment="Payment due date for this term")
    start_date: dt.date | None = Column(Date, nullable=True)
    end_date: dt.date | None = Column(Date, nullable=True)

    # Added by migration 140000
    term_number: int = Column(
        Integer,
        nullable=False,
        server_default="1",
        comment="Ordering within the academic year. 1=first term. Annual components apply to term_number=1 only.",
    )
    is_active: bool = Column(Boolean, nullable=False, server_default="true")
    grace_days: int = Column(
        Integer,
        nullable=False,
        server_default="0",
        comment="Days after due_date before late fees apply for this term. Overrides global policy.",
    )

    created_at: dt.datetime = Column(
        "created_at",
        __import__("sqlalchemy").DateTime(timezone=True),
        nullable=False,
        server_default=__import__("sqlalchemy").func.now(),
    )

    # ── Relationships ──────────────────────────────────────────────────────
    invoices: Mapped[list[Invoice]] = relationship(
        "Invoice",
        back_populates="fee_term",
        lazy="select",
    )

    @property
    def is_first_term(self) -> bool:
        """True when this is the first billing term (annual components apply here)."""
        return self.term_number == 1

    def __repr__(self) -> str:
        return (
            f"<FeeTerm id={self.id} name={self.name!r} "
            f"term_number={self.term_number} due={self.due_date}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# FeeTemplate
# ──────────────────────────────────────────────────────────────────────────────

class FeeTemplate(Base, SchoolIsolatedMixin, TimestampMixin):
    """
    Named collection of fee components with per-component amounts.

    Examples: 'Class 5 Boys 2025-26', 'Class 5 Girls 2025-26',
    'High School Day Scholar', 'Primary Hosteller'.

    A template is assigned to one or more (class + segment) pairs
    via ClassFeeAssignment. The total_amount is a denormalised
    sum of component amounts for quick display; it should be
    recomputed whenever template_components change.

    Note: The tax_percentage and is_tax_inclusive columns are legacy
    fields from the base schema. GST is now handled per-component.
    They are kept to avoid breaking existing data.
    """

    __tablename__ = "fee_templates"

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    academic_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: str = Column(String(100), nullable=False)
    description: str | None = Column(Text, nullable=True)
    currency: str = Column(String(3), nullable=False, server_default="INR")
    total_amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        server_default="0.00",
        comment="Denormalised sum of all component amounts. Recompute on any component change.",
    )
    is_active: bool = Column(Boolean, nullable=False, server_default="true")

    # Legacy tax fields — GST is now per-component
    tax_percentage: Decimal = Column(Numeric(5, 2), nullable=False, server_default="0.00")
    is_tax_inclusive: bool = Column(Boolean, nullable=False, server_default="false")

    # ── Relationships ──────────────────────────────────────────────────────
    template_components: Mapped[list[FeeTemplateComponent]] = relationship(
        "FeeTemplateComponent",
        back_populates="template",
        lazy="selectin",           # always needed with the template
        cascade="all, delete-orphan",
        order_by="FeeTemplateComponent.display_order",
    )
    class_assignments: Mapped[list[ClassFeeAssignment]] = relationship(
        "ClassFeeAssignment",
        back_populates="template",
        lazy="select",
    )

    @property
    def component_count(self) -> int:
        return len(self.template_components)

    def __repr__(self) -> str:
        return (
            f"<FeeTemplate id={self.id} name={self.name!r} "
            f"school_id={self.school_id} year={self.academic_year_id}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# FeeTemplateComponent
# ──────────────────────────────────────────────────────────────────────────────

class FeeTemplateComponent(Base):
    """
    Junction table linking FeeTemplate to FeeComponent with per-line config.

    Each row defines:
    - The rupee amount charged for this component within this template.
    - An optional GST override (overrides the component-level gst_rate).
    - applicable_terms: list of fee_term IDs this line applies to.
      NULL = all terms. Set to [term_1_id] for annual components
      (uniform, books) so they only appear on Term 1 invoices.
    - display_order: controls line item ordering on the invoice.

    Note: No SchoolIsolatedMixin or TimestampMixin — school isolation
    is enforced through the parent FeeTemplate.fee_template.school_id.
    The DB table has no created_at / updated_at columns.
    """

    __tablename__ = "fee_template_components"

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    template_id: int = Column(
        Integer,
        ForeignKey("fee_templates.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    component_id: int = Column(
        Integer,
        ForeignKey("fee_components.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Legacy FK — kept for backward compat; use applicable_terms for new code
    fee_term_id: int | None = Column(
        Integer,
        ForeignKey("fee_terms.id", ondelete="SET NULL"),
        nullable=True,
    )

    amount: Decimal = Column(
        Numeric(12, 2),
        nullable=False,
        comment="Rupee amount for this component in this template.",
    )

    # GST override (migration 100000)
    gst_rate_override: Decimal | None = Column(
        Numeric(5, 2),
        nullable=True,
        comment="Overrides component.gst_rate for this template only. NULL = use component default.",
    )
    is_tax_inclusive: bool = Column(
        Boolean,
        nullable=False,
        server_default="false",
        comment="True = amount already includes GST. False = GST added on top.",
    )

    # Term scoping (migration 100000)
    applicable_terms: list[int] | None = Column(
        ARRAY(Integer),
        nullable=True,
        comment=(
            "Array of fee_term IDs this component applies to. "
            "NULL = all terms. [term_1_id] = annual component (term 1 only)."
        ),
    )

    display_order: int = Column(Integer, nullable=False, server_default="0")

    # ── Relationships ──────────────────────────────────────────────────────
    template: Mapped[FeeTemplate] = relationship(
        "FeeTemplate",
        back_populates="template_components",
        lazy="select",
    )
    component: Mapped[FeeComponent] = relationship(
        "FeeComponent",
        back_populates="template_components",
        lazy="selectin",           # component details always needed with line
    )

    def effective_gst_rate(self) -> Decimal:
        """
        Return the GST rate to use for this line item.
        Override takes precedence; falls back to component default.
        """
        if self.gst_rate_override is not None:
            return self.gst_rate_override
        return self.component.gst_rate if self.component else Decimal("0.00")

    def applies_to_term(self, term_id: int) -> bool:
        """
        Return True if this component line applies to the given term.

        None means all terms; otherwise checks membership in the list.
        """
        if self.applicable_terms is None:
            return True
        return term_id in self.applicable_terms

    def __repr__(self) -> str:
        return (
            f"<FeeTemplateComponent template={self.template_id} "
            f"component={self.component_id} amount={self.amount}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# ClassFeeAssignment
# ──────────────────────────────────────────────────────────────────────────────

class ClassFeeAssignment(Base, SchoolIsolatedMixin, TimestampMixin):
    """
    Maps a FeeTemplate to a class + student segment for an academic year.

    Replaces the broken class_fee_structure table which had UNIQUE(class_id)
    preventing boys/girls template differentiation within the same class.

    Unique constraint: (class_id, segment, academic_year_id).

    Segment resolution rule (applied by InvoiceGenerationService):
        Specific segment (boys/girls) takes precedence over 'all'.
        If no boys/girls template exists, 'all' is used as fallback.
        If no assignment found at all, the student is skipped with a WARNING log.

    Examples:
        Class 5A, boys  → Template 'Class 5 Boys 2025-26'
        Class 5A, girls → Template 'Class 5 Girls 2025-26'
        Class 6A, all   → Template 'Class 6 2025-26'  (no gender split)
    """

    __tablename__ = "class_fee_assignments"

    __table_args__ = (
        UniqueConstraint(
            "class_id", "segment", "academic_year_id",
            name="uq_class_fee_assignment",
        ),
    )

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    class_id: int = Column(
        Integer,
        ForeignKey("classes.class_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    template_id: int = Column(
        Integer,
        ForeignKey("fee_templates.id", ondelete="RESTRICT"),
        nullable=False,
    )
    academic_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    segment: str = Column(
        _CLASS_FEE_SEGMENT,
        nullable=False,
        server_default="all",
        comment=(
            "Student segment this template applies to. "
            "'all'=everyone, 'boys'/'girls'=gender split, "
            "'hosteller'/'day_scholar'=boarding split."
        ),
    )
    is_active: bool = Column(Boolean, nullable=False, server_default="true")
    created_by: str | None = Column(
        "created_by",
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    # ── Relationships ──────────────────────────────────────────────────────
    template: Mapped[FeeTemplate] = relationship(
        "FeeTemplate",
        back_populates="class_assignments",
        lazy="select",
    )

    def __repr__(self) -> str:
        return (
            f"<ClassFeeAssignment id={self.id} class={self.class_id} "
            f"segment={self.segment!r} template={self.template_id} "
            f"year={self.academic_year_id}>"
        )


# ──────────────────────────────────────────────────────────────────────────────
# FeePaymentPolicy
# ──────────────────────────────────────────────────────────────────────────────

class FeePaymentPolicy(Base, SchoolIsolatedMixin, TimestampMixin):
    """
    School-level fee collection configuration for an academic year.

    One row per (school_id, academic_year_id). Must exist before any
    invoice can be generated for that school/year combination.

    IMMUTABILITY RULE: Once any issued invoice exists for a school+year,
    this policy record is locked. FeeStructureService raises
    PolicyLockedError on any update attempt.

    Key fields:
        payment_mode            — term_based / annual_upfront / flexible
        allow_partial_payment   — Whether parents can pay < full invoice
        partial_allocation_method — How partial payments are split across components
        late_fee_type           — flat_per_day / pct_per_month / none
        late_fee_value          — Rupees/day or percentage/month
        late_fee_grace_days     — Days after due_date before late fee starts
        late_fee_max_cap        — Maximum total late fee in rupees (NULL = no cap)
    """

    __tablename__ = "fee_payment_policies"

    __table_args__ = (
        UniqueConstraint(
            "school_id", "academic_year_id",
            name="uq_fee_payment_policy",
        ),
    )

    id: int = Column(Integer, primary_key=True, autoincrement=True)
    academic_year_id: int = Column(
        Integer,
        ForeignKey("academic_years.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    payment_mode: str = Column(
        _FEE_PAYMENT_MODE,
        nullable=False,
        server_default="term_based",
    )

    # Partial payment config
    allow_partial_payment: bool = Column(Boolean, nullable=False, server_default="false")
    partial_requires_approval: bool = Column(Boolean, nullable=False, server_default="true")
    min_partial_payment_pct: Decimal | None = Column(
        Numeric(5, 2),
        nullable=True,
        comment="Minimum % of invoice due in one payment. NULL = any amount accepted.",
    )
    partial_allocation_method: str = Column(
        _FEE_PARTIAL_ALLOCATION_METHOD,
        nullable=False,
        server_default="school_choice",
    )

    # Late fee config
    late_fee_type: str = Column(
        _FEE_LATE_FEE_TYPE,
        nullable=False,
        server_default="flat_per_day",
    )
    late_fee_value: Decimal = Column(
        Numeric(10, 2),
        nullable=False,
        server_default="0.00",
        comment="flat_per_day: rupees/day. pct_per_month: % of outstanding per month.",
    )
    late_fee_grace_days: int = Column(
        Integer,
        nullable=False,
        server_default="0",
        comment="Days after due_date before late fees start accruing.",
    )
    late_fee_max_cap: Decimal | None = Column(
        Numeric(10, 2),
        nullable=True,
        comment="Maximum total late fee in rupees. NULL = no cap.",
    )

    is_active: bool = Column(Boolean, nullable=False, server_default="true")
    created_by: str | None = Column(
        "created_by",
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    @property
    def has_late_fee(self) -> bool:
        """True when the school charges late fees."""
        return self.late_fee_type != "none" and self.late_fee_value > 0

    def __repr__(self) -> str:
        return (
            f"<FeePaymentPolicy id={self.id} school={self.school_id} "
            f"year={self.academic_year_id} mode={self.payment_mode!r}>"
        )