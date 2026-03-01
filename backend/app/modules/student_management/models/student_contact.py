"""
StudentContact Model — Parent / Guardian Contact Records

Maps to the ``student_contacts`` table which stores contact information for
parents, guardians, and other family members associated with a student.

Tenant Isolation Strategy
-------------------------
The ``student_contacts`` table does **NOT** have a ``school_id`` column.
Tenant isolation is achieved through the join chain:
``student_contacts.student_id → students.student_id → students.school_id``.

No ``SchoolIsolatedMixin`` is used because the database table has no
``school_id`` column.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.student_management.models.student import Student


class StudentContact(Base):
    """
    Parent / guardian / family contact record for a student.

    Each student can have multiple contacts.  One contact per student can be
    flagged as ``is_primary_contact = True`` (enforced by service layer).

    Attributes
    ----------
    id : int
        Auto-incrementing primary key.
    student_id : int
        FK → ``students.student_id``.  NOT NULL.
    profile_user_id : UUID | None
        FK → ``profiles.user_id``.  The parent's login account UUID.
        Nullable because not all contacts have login accounts.
    name : str
        Full name of the contact person.
    phone : str
        Primary phone number.  Validated by DB CHECK constraint
        (``is_valid_phone``).
    email : str | None
        Email address.  Validated by DB CHECK constraint
        (``is_valid_email``).
    relationship_type : str
        Relationship to the student.  DB CHECK constrains values to:
        Father, Mother, Guardian, Grandfather, Grandmother, Uncle,
        Aunt, Sibling, Other.
    is_primary_contact : bool | None
        Whether this is the primary contact.  Default: False.
        Only one contact per student should be True (service-enforced).
    is_emergency_contact : bool | None
        Whether this contact should be called in emergencies.
        Default: False.
    has_custody : bool | None
        Whether this contact has legal custody.  Default: True.
    can_pickup : bool | None
        Whether this contact is authorised to pick up the student.
        Default: True.  Used by front desk visitor management.
    custody_notes : str | None
        Additional notes about custody arrangements.
    is_active : bool | None
        Whether this contact record is active.  Default: True.
    """

    __tablename__ = "student_contacts"

    __table_args__ = (
        {
            "comment": (
                "Parent/guardian contact records for students. "
                "Tenant isolation via student_id → students → school_id chain."
            ),
        },
    )

    # ------------------------------------------------------------------
    # Primary key
    # ------------------------------------------------------------------
    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
        comment="Auto-incrementing primary key",
    )

    # ------------------------------------------------------------------
    # Student link
    # ------------------------------------------------------------------
    student_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="FK → students.student_id — the student this contact belongs to",
    )

    # ------------------------------------------------------------------
    # Auth link (parent login)
    # ------------------------------------------------------------------
    profile_user_id: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="FK → profiles.user_id — parent's login account UUID (nullable)",
    )

    # ------------------------------------------------------------------
    # Contact details
    # ------------------------------------------------------------------
    name: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment="Full name of the contact person",
    )
    phone: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment="Primary phone number — validated by DB CHECK (is_valid_phone)",
    )
    email: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        comment="Email address — validated by DB CHECK (is_valid_email)",
    )
    relationship_type: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment=(
            "Relationship to the student. DB CHECK constrains values to: "
            "Father, Mother, Guardian, Grandfather, Grandmother, "
            "Uncle, Aunt, Sibling, Other"
        ),
    )

    # ------------------------------------------------------------------
    # Flags
    # ------------------------------------------------------------------
    is_primary_contact: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="false",
        comment="Whether this is the primary contact (one per student, service-enforced)",
    )
    is_emergency_contact: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="false",
        comment="Whether this contact should be called in emergencies",
    )
    has_custody: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
        comment="Whether this contact has legal custody of the student",
    )
    can_pickup: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
        comment="Whether this contact is authorised to pick up the student",
    )

    # ------------------------------------------------------------------
    # Additional info
    # ------------------------------------------------------------------
    custody_notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Additional notes about custody arrangements",
    )
    is_active: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
        comment="Whether this contact record is currently active",
    )

    # ------------------------------------------------------------------
    # Timestamps
    # ------------------------------------------------------------------
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
        comment="Row creation timestamp (UTC, set by database)",
    )
    updated_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
        onupdate=func.now(),
        comment="Last modification timestamp (UTC, refreshed on every UPDATE)",
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    student: Mapped["Student"] = relationship(
        "Student",
        back_populates="contacts",
        lazy="joined",
    )

    # ------------------------------------------------------------------
    # Dunder methods
    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        return (
            f"<StudentContact(id={self.id}, student_id={self.student_id}, "
            f"name={self.name!r}, relationship_type={self.relationship_type!r})>"
        )
