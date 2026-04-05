"""
Finance Module — Sibling Discount Models (Gap 13)
==================================================
Tables:
    student_family_links          — per-student family membership + rank
    school_sibling_discount_config — per-school rank→discount mapping

sibling_rank semantics:
    Rank 1 = first/eldest enrolled child (no sibling discount)
    Rank 2 = second child (gets rank-2 discount)
    Rank 3 = third child (gets rank-3 discount)
    Ranks are re-evaluated whenever a sibling is added or deactivated.

Rank assignment rule:
    Within a family, rank is assigned by admission_date ASC on the students table.
    The student with the earliest admission_date gets rank 1.
    Ties broken by student_id ASC (arbitrary but deterministic).
"""

from __future__ import annotations

import datetime as dt
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID

from app.core.mixins import SchoolIsolatedMixin, TimestampMixin
from app.db.base import Base


class StudentFamilyLink(Base, SchoolIsolatedMixin, TimestampMixin):
    """
    Links a student to a family group (shared family_id UUID).

    Multiple students with the same family_id are siblings.
    sibling_rank is maintained by SiblingDiscountService.
    """

    __tablename__ = "student_family_links"

    __table_args__ = (
        UniqueConstraint(
            "school_id", "student_id",
            name="uq_student_family_school",
        ),
    )

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)

    student_id: int = Column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    family_id: UUID = Column(
        PG_UUID(as_uuid=True),
        nullable=False,
        index=True,
        comment="UUID shared by all students in the same family.",
    )
    sibling_rank: int = Column(
        SmallInteger,
        nullable=False,
        server_default="1",
        comment="1 = first enrolled (no discount), 2+ = gets sibling discount.",
    )
    family_name: str | None = Column(
        String(100),
        nullable=True,
        comment="Optional family name for display (e.g. 'Sharma Family').",
    )
    is_active: bool = Column(
        Boolean,
        nullable=False,
        server_default="true",
        comment="FALSE = removed from family group (soft-delete).",
    )
    created_by: str | None = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    @property
    def gets_sibling_discount(self) -> bool:
        """True when this student qualifies for a sibling discount (rank >= 2)."""
        return self.sibling_rank >= 2

    def __repr__(self) -> str:
        return (
            f"<StudentFamilyLink id={self.id} "
            f"student={self.student_id} "
            f"family={self.family_id} "
            f"rank={self.sibling_rank}>"
        )


class SiblingDiscountConfig(Base, SchoolIsolatedMixin, TimestampMixin):
    """
    Per-school configuration: which discount applies at each sibling rank.

    Example:
        school=1, sibling_rank=2, discount_id=5   (10% off tuition)
        school=1, sibling_rank=3, discount_id=6   (20% off tuition)

    Rank 1 is never configured here — first child pays full.
    UNIQUE (school_id, sibling_rank) — one discount per rank per school.
    """

    __tablename__ = "school_sibling_discount_config"

    __table_args__ = (
        UniqueConstraint(
            "school_id", "sibling_rank",
            name="uq_sibling_rank_per_school",
        ),
    )

    id: int = Column(BigInteger, primary_key=True, autoincrement=True)

    sibling_rank: int = Column(
        SmallInteger,
        nullable=False,
        comment="Sibling rank this config applies to (>= 2).",
    )
    discount_id: int = Column(
        Integer,
        ForeignKey("discounts.id", ondelete="RESTRICT"),
        nullable=False,
        comment="Discount to auto-assign to students with this sibling rank.",
    )
    is_active: bool = Column(
        Boolean,
        nullable=False,
        server_default="true",
    )
    created_by: str | None = Column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )

    def __repr__(self) -> str:
        return (
            f"<SiblingDiscountConfig school={self.school_id} "
            f"rank={self.sibling_rank} discount={self.discount_id}>"
        )