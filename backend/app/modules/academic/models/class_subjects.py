"""
ClassSubject Model — Many-to-Many: Class ↔ Subject

Maps which subjects are taught in which classes, with an optional stream
filter and primary teacher assignment.

Tenant isolation is inherited through the class FK (class → school).
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.academic.models.class_ import Class
    from app.modules.academic.models.stream import Stream
    from app.modules.academic.models.subject import Subject


class ClassSubject(Base):
    """
    Class ↔ Subject mapping with optional teacher and stream.

    Attributes
    ----------
    id : int
        Auto-incrementing primary key.
    class_id : int
        FK → ``classes.class_id``.
    subject_id : int
        FK → ``subjects.subject_id``.
    stream_id : int | None
        FK → ``streams.id``.  Filters subject to a specific stream.
    is_elective : bool | None
        Whether this subject is an elective in this class.
    primary_teacher_id : int | None
        FK → ``teachers.teacher_id``.  The primary teacher for this
        class-subject combination.
    created_at : datetime | None
        Row creation timestamp.
    """

    __tablename__ = "class_subjects"

    __table_args__ = (
        UniqueConstraint("class_id", "subject_id", name="uq_class_subject"),
    )

    # ------------------------------------------------------------------
    # Primary key
    # ------------------------------------------------------------------
    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )

    # ------------------------------------------------------------------
    # Foreign keys
    # ------------------------------------------------------------------
    class_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("classes.class_id"),
        nullable=False,
        index=True,
        comment="FK to classes.class_id",
    )
    subject_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("subjects.subject_id"),
        nullable=False,
        index=True,
        comment="FK to subjects.subject_id",
    )
    stream_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("streams.id"),
        nullable=True,
        comment="FK to streams.id — optional stream filter",
    )
    primary_teacher_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("teachers.teacher_id"),
        nullable=True,
        comment="FK to teachers.teacher_id — primary teacher",
    )

    # ------------------------------------------------------------------
    # Core fields
    # ------------------------------------------------------------------
    is_elective: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="false",
        comment="Whether this subject is an elective in this class",
    )

    # ------------------------------------------------------------------
    # Timestamps
    # ------------------------------------------------------------------
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    class_: Mapped[Class] = relationship(
        "Class",
        lazy="noload",
    )
    subject: Mapped[Subject] = relationship(
        "Subject",
        lazy="noload",
    )
    stream: Mapped[Stream | None] = relationship(
        "Stream",
        lazy="noload",
    )
    class_: Mapped[Class] = relationship(
        "Class",
        lazy="noload",
        back_populates="class_subjects",
    )
    # NOTE: teacher relationship deferred until Teacher model exists

    # ------------------------------------------------------------------
    # Dunder methods
    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        return (
            f"<ClassSubject(id={self.id}, class_id={self.class_id}, "
            f"subject_id={self.subject_id})>"
        )