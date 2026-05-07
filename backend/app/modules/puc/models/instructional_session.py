"""Concrete per-date instructional session for a PUC offering."""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    Time,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.modules.puc.models.db_enums import PUC_SESSION_TYPE_DB

if TYPE_CHECKING:
    from app.modules.core.models.school import School
    from app.modules.puc.models.subject_attendance import PucSubjectAttendance
    from app.modules.puc.models.subject_offering import PucSubjectOffering


class PucInstructionalSession(Base):
    __tablename__ = "puc_instructional_sessions"
    __table_args__ = (
        UniqueConstraint(
            "offering_id",
            "session_date",
            "period_number",
            name="uq_puc_session",
        ),
        Index("idx_puc_sess_date", "school_id", "session_date"),
        Index("idx_puc_sess_offering_date", "offering_id", "session_date"),
        Index(
            "idx_puc_sess_conducted_by",
            "conducted_by",
            postgresql_where=text("conducted_by IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    school_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("schools.school_id", ondelete="CASCADE"),
        nullable=False,
    )
    offering_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("puc_subject_offerings.id", ondelete="CASCADE"),
        nullable=False,
    )
    session_date: Mapped[dt.date] = mapped_column(Date, nullable=False)
    period_number: Mapped[int | None] = mapped_column(SmallInteger, nullable=True)
    session_type: Mapped[str] = mapped_column(
        PUC_SESSION_TYPE_DB,
        nullable=False,
        server_default="theory",
    )
    start_time: Mapped[dt.time | None] = mapped_column(Time, nullable=True)
    end_time: Mapped[dt.time | None] = mapped_column(Time, nullable=True)
    topic: Mapped[str | None] = mapped_column(String(255), nullable=True)
    conducted_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
    )
    is_cancelled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false",
    )
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(),
    )

    school: Mapped[School] = relationship("School", lazy="noload")
    offering: Mapped[PucSubjectOffering] = relationship(
        "PucSubjectOffering",
        back_populates="instructional_sessions",
        lazy="noload",
    )
    attendance_rows: Mapped[list[PucSubjectAttendance]] = relationship(
        "PucSubjectAttendance",
        back_populates="session",
        cascade="all, delete-orphan",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return (
            f"<PucInstructionalSession(id={self.id}, offering_id={self.offering_id}, "
            f"session_date={self.session_date!r})>"
        )


__all__ = ["PucInstructionalSession"]
