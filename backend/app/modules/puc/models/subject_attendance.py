"""Per-session PUC subject attendance (RANGE-partitioned by attendance_date)."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, Index, Integer, String, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.modules.puc.models.db_enums import PUC_ATTENDANCE_STATUS_DB, PUC_SESSION_TYPE_DB

if TYPE_CHECKING:
    from app.modules.academic.models.subjects import Subject
    from app.modules.core.models.school import School
    from app.modules.puc.models.instructional_session import PucInstructionalSession
    from app.modules.puc.models.subject_offering import PucSubjectOffering
    from app.modules.student_management.models.student import Student


class PucSubjectAttendance(Base):
    __tablename__ = "puc_subject_attendance"
    __table_args__ = (
        Index(
            "idx_puc_sa_student_subject_date",
            "student_id",
            "subject_id",
            "attendance_date",
        ),
        Index("idx_puc_sa_school_date", "school_id", "attendance_date"),
        Index("idx_puc_sa_session", "session_id"),
        Index("idx_puc_sa_offering_date", "offering_id", "attendance_date"),
        Index(
            "idx_puc_sa_cascade",
            "is_cascade",
            "cascade_source",
            postgresql_where=text("is_cascade = true"),
        ),
        {"postgresql_partition_by": "RANGE (attendance_date)"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    attendance_date: Mapped[dt.date] = mapped_column(Date, primary_key=True, nullable=False)
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id", ondelete="CASCADE"),
        nullable=False,
    )
    student_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
    )
    session_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("puc_instructional_sessions.id", ondelete="CASCADE"),
        nullable=False,
    )
    subject_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id", ondelete="RESTRICT"),
        nullable=False,
    )
    offering_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("puc_subject_offerings.id", ondelete="CASCADE"),
        nullable=False,
    )
    status: Mapped[str] = mapped_column(PUC_ATTENDANCE_STATUS_DB, nullable=False)
    session_type: Mapped[str] = mapped_column(
        PUC_SESSION_TYPE_DB,
        nullable=False,
        server_default="theory",
    )
    is_cascade: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false",
    )
    cascade_source: Mapped[str | None] = mapped_column(String(50), nullable=True)
    recorded_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
        onupdate=func.now(),
    )

    school: Mapped[School] = relationship("School", lazy="noload")
    session: Mapped[PucInstructionalSession] = relationship(
        "PucInstructionalSession",
        back_populates="attendance_rows",
        lazy="noload",
    )
    student: Mapped[Student] = relationship("Student", lazy="noload")
    subject: Mapped[Subject] = relationship("Subject", lazy="noload")
    offering: Mapped[PucSubjectOffering] = relationship(
        "PucSubjectOffering",
        back_populates="attendance_records",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return (
            f"<PucSubjectAttendance(id={self.id}, session_id={self.session_id}, "
            f"student_id={self.student_id})>"
        )


__all__ = ["PucSubjectAttendance"]
