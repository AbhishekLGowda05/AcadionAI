"""
StudentDocument Model — Student Document Records

Maps to the ``student_documents`` table which stores metadata about documents
uploaded for students (birth certificates, Aadhaar, transfer certificates,
medical certificates, etc.).

The actual file content is stored in object storage (R2/S3).  This table
only tracks metadata: file name, storage path, MIME type, size, verification
status, and encryption state.

Tenant Isolation Strategy
-------------------------
The ``student_documents`` table has a direct ``school_id`` column
(FK → schools.school_id).  Multi-tenancy is enforced via
``SchoolIsolatedMixin`` at the ORM level and Supabase RLS at the DB level.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.core.mixins import SchoolIsolatedMixin

if TYPE_CHECKING:
    from app.modules.student_management.models.student import Student


class StudentDocument(Base, SchoolIsolatedMixin):
    """
    Document metadata record for a student.

    Stores metadata about uploaded documents.  The actual file bytes live
    in object storage (e.g. R2).  The ``storage_path`` column holds the
    object-storage key, following the convention:
    ``school-{school_id}/students/{student_id}/docs/{type}/{filename}``

    Attributes
    ----------
    id : int
        Auto-incrementing BIGINT primary key.
    student_id : int
        FK → ``students.student_id``.  NOT NULL.
    school_id : int
        FK → ``schools.school_id``.  Tenant isolation key
        (via SchoolIsolatedMixin).
    document_type : str
        Type of document.  DB CHECK constrains values to:
        aadhaar, birth_certificate, transfer_certificate, marksheet,
        photo, medical_certificate, income_certificate,
        caste_certificate, residence_proof, other.
    document_name : str
        Original filename for display purposes.
    storage_path : str
        Object-storage key / path where the file is stored.
    file_size_bytes : int | None
        File size in bytes for storage quota tracking.
    mime_type : str | None
        MIME type (e.g. 'image/jpeg', 'application/pdf').
    is_verified : bool | None
        Whether the document has been verified against the original.
        Default: False.
    verified_by : UUID | None
        FK → ``profiles.user_id``.  Staff member who verified.
    verified_at : datetime | None
        Timestamp when the document was verified.
    is_encrypted : bool | None
        Whether the stored file is encrypted at rest.  Default: False.
    encryption_key_id : int | None
        Reference to the encryption key used (if encrypted).
    uploaded_by : UUID
        FK → ``profiles.user_id``.  NOT NULL — who uploaded the document.
    uploaded_at : datetime | None
        Timestamp when the document was uploaded.  Default: now().
    notes : str | None
        Admin notes about the document.
    """

    __tablename__ = "student_documents"

    __table_args__ = (
        Index("ix_student_documents_student_id", "student_id"),
        Index("ix_student_documents_school_id", "school_id"),
        {
            "comment": (
                "Document metadata for student files stored in object storage. "
                "Tenant isolation via school_id FK."
            ),
        },
    )

    # ------------------------------------------------------------------
    # Primary key
    # ------------------------------------------------------------------
    id: Mapped[int] = mapped_column(
        BigInteger,
        primary_key=True,
        autoincrement=True,
        comment="Auto-incrementing BIGINT primary key",
    )

    # ------------------------------------------------------------------
    # Student link
    # ------------------------------------------------------------------
    student_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("students.student_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="FK → students.student_id — the student this document belongs to",
    )

    # ------------------------------------------------------------------
    # school_id is inherited from SchoolIsolatedMixin
    # ------------------------------------------------------------------

    # ------------------------------------------------------------------
    # Document metadata
    # ------------------------------------------------------------------
    document_type: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment=(
            "Document type. DB CHECK constrains to: aadhaar, birth_certificate, "
            "transfer_certificate, marksheet, photo, medical_certificate, "
            "income_certificate, caste_certificate, residence_proof, other"
        ),
    )
    document_name: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment="Original filename for display purposes",
    )
    storage_path: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment=(
            "Object-storage key. Convention: "
            "school-{school_id}/students/{student_id}/docs/{type}/{filename}"
        ),
    )
    file_size_bytes: Mapped[int | None] = mapped_column(
        BigInteger,
        nullable=True,
        comment="File size in bytes for storage quota tracking",
    )
    mime_type: Mapped[str | None] = mapped_column(
        String,
        nullable=True,
        comment="MIME type, e.g. 'image/jpeg', 'application/pdf'",
    )

    # ------------------------------------------------------------------
    # Verification
    # ------------------------------------------------------------------
    is_verified: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="false",
        comment="Whether the document has been verified against the original",
    )
    verified_by: Mapped[str | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=True,
        comment="FK → profiles.user_id — staff member who verified the document",
    )
    verified_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="Timestamp when the document was verified",
    )

    # ------------------------------------------------------------------
    # Encryption
    # ------------------------------------------------------------------
    is_encrypted: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="false",
        comment="Whether the stored file is encrypted at rest",
    )
    encryption_key_id: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
        comment="Reference to the encryption key used (if encrypted)",
    )

    # ------------------------------------------------------------------
    # Upload tracking
    # ------------------------------------------------------------------
    uploaded_by: Mapped[str] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("profiles.user_id", ondelete="SET NULL"),
        nullable=False,
        comment="FK → profiles.user_id — who uploaded the document (NOT NULL)",
    )
    uploaded_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
        comment="Timestamp when the document was uploaded",
    )

    # ------------------------------------------------------------------
    # Notes
    # ------------------------------------------------------------------
    notes: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
        comment="Admin notes about the document",
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    student: Mapped["Student"] = relationship(
        "Student",
        back_populates="documents",
        lazy="joined",
    )

    # ------------------------------------------------------------------
    # Dunder methods
    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        return (
            f"<StudentDocument(id={self.id}, student_id={self.student_id}, "
            f"document_type={self.document_type!r}, document_name={self.document_name!r})>"
        )
