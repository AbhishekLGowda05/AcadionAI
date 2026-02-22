"""
School Model — Multi-Tenant Root Entity

The ``School`` model is the foundation of the entire multi-tenant system.
Every piece of data in this ERP ultimately traces back to a school.

Key design decisions:
- Primary key is ``school_id`` (matches the existing database schema).
- No ``SchoolIsolatedMixin`` — a school does not reference itself.
- Timestamps are inline (not via mixin) because the DB uses ``created_at``
  and ``updated_at`` without the ``is_deleted``/``deleted_at`` soft-delete
  columns present on the ``schools`` table.
- Encrypted payment gateway fields (``razorpay_*``) stored as ``LargeBinary``
  because the database holds ``bytea`` ciphertext managed by the encryption
  infrastructure.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING, Any
from uuid import UUID as PyUUID

from sqlalchemy import Boolean, DateTime, LargeBinary, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.core.models.academic_year import AcademicYear
    from app.modules.core.models.ai_usage import AIUsageRecord, SchoolAIQuota
    from app.modules.core.models.audit_log import AuditLog
    from app.modules.core.models.feature_flag import SchoolFeatureFlag
    from app.modules.core.models.module import SchoolModule
    from app.modules.core.models.profile import Profile
    from app.modules.core.models.service_api_key import ServiceAPIKey
    from app.modules.core.models.settings import SchoolConfigCache, SchoolSetting


class School(Base):
    """
    Represents a school (tenant) in the multi-tenant ERP.

    Every school is an isolated tenant.  All school-specific data in the
    system carries a ``school_id`` foreign key back to this table.

    Attributes
    ----------
    school_id : int
        Auto-incrementing primary key.
    name : str
        Official school name.
    logo_url : str | None
        URL to the school's logo in object storage.
    address, city, state, postal_code, country : str | None
        Physical address components.
    phone_number : str | None
        Contact phone (validated by DB check constraint).
    email : str | None
        Administrative email (validated by DB check constraint).
    website : str | None
        School website URL.
    configuration : dict
        Arbitrary JSON configuration blob.
    razorpay_key_id_encrypted : bytes | None
        AES-encrypted Razorpay key ID.
    razorpay_key_secret_encrypted : bytes | None
        AES-encrypted Razorpay key secret.
    razorpay_webhook_secret_encrypted : bytes | None
        AES-encrypted Razorpay webhook secret.
    is_active : bool
        Whether the school is currently operational.
    is_suspended : bool
        Administratively suspended (overrides ``is_active``).
    suspension_reason : str | None
        Reason for suspension (if any).
    data_retention_policy : dict
        JSON describing how long different data categories are retained.
    created_at : datetime
        Row creation timestamp (DB default).
    updated_at : datetime
        Last modification timestamp (DB default + onupdate).
    """

    __tablename__ = "schools"

    # ------------------------------------------------------------------
    # Primary key
    # ------------------------------------------------------------------
    school_id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
        comment="Auto-incrementing tenant identifier",
    )

    # ------------------------------------------------------------------
    # Ownership — which super_admin created this school
    # ------------------------------------------------------------------
    # NOTE: The FK to auth.users exists in the real DB but is NOT declared
    # here because ``auth.users`` is managed by Supabase and has no
    # SQLAlchemy model.  Declaring ForeignKey("auth.users.id") causes
    # NoReferencedTableError at flush time.
    created_by: Mapped[PyUUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        nullable=True,
        index=True,
        comment="UUID of the super_admin who created this school",
    )

    # ------------------------------------------------------------------
    # Identity & branding
    # ------------------------------------------------------------------
    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Official school name",
    )
    logo_url: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
        comment="URL to the school logo in object storage",
    )

    # ------------------------------------------------------------------
    # Address
    # ------------------------------------------------------------------
    address: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(String(100), nullable=True)
    state: Mapped[str | None] = mapped_column(String(100), nullable=True)
    postal_code: Mapped[str | None] = mapped_column(String(20), nullable=True)
    country: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
        server_default="India",
    )


    # ------------------------------------------------------------------
    # Contact
    # ------------------------------------------------------------------
    phone_number: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
        comment="Contact phone — validated by DB CHECK constraint",
    )
    email: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        comment="Admin email — validated by DB CHECK constraint",
    )
    website: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # ------------------------------------------------------------------
    # Configuration
    # ------------------------------------------------------------------
    configuration: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
        server_default="{}",
        comment="Arbitrary school-level configuration JSON",
    )

    # ------------------------------------------------------------------
    # Payment gateway (encrypted at-rest)
    # ------------------------------------------------------------------
    razorpay_key_id_encrypted: Mapped[bytes | None] = mapped_column(
        LargeBinary, nullable=True,
    )
    razorpay_key_secret_encrypted: Mapped[bytes | None] = mapped_column(
        LargeBinary, nullable=True,
    )
    razorpay_webhook_secret_encrypted: Mapped[bytes | None] = mapped_column(
        LargeBinary, nullable=True,
    )

    # ------------------------------------------------------------------
    # Status flags
    # ------------------------------------------------------------------
    is_active: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="true",
        comment="Whether the school is currently operational",
    )
    is_suspended: Mapped[bool | None] = mapped_column(
        Boolean,
        nullable=True,
        server_default="false",
        comment="Administratively suspended — overrides is_active",
    )
    suspension_reason: Mapped[str | None] = mapped_column(
        Text, nullable=True,
    )

    # ------------------------------------------------------------------
    # Data governance
    # ------------------------------------------------------------------
    data_retention_policy: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB,
        nullable=True,
        server_default='{"audit_logs": "2 years", "student_records": "permanent"}',
        comment="JSON describing data retention periods per category",
    )

    # ------------------------------------------------------------------
    # Timestamps
    # ------------------------------------------------------------------
    created_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
    )
    updated_at: Mapped[dt.datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # ------------------------------------------------------------------
    # Relationships (lazy-loaded by default)
    # ------------------------------------------------------------------
    academic_years: Mapped[list[AcademicYear]] = relationship(
        "AcademicYear",
        back_populates="school",
        lazy="selectin",
    )
    profiles: Mapped[list[Profile]] = relationship(
        "Profile",
        back_populates="school",
        lazy="noload",
    )
    school_modules: Mapped[list[SchoolModule]] = relationship(
        "SchoolModule",
        back_populates="school",
        lazy="noload",
    )
    school_feature_flags: Mapped[list[SchoolFeatureFlag]] = relationship(
        "SchoolFeatureFlag",
        back_populates="school",
        lazy="noload",
    )
    ai_quota: Mapped[SchoolAIQuota | None] = relationship(
        "SchoolAIQuota",
        back_populates="school",
        uselist=False,
        lazy="noload",
    )
    ai_usage_records: Mapped[list[AIUsageRecord]] = relationship(
        "AIUsageRecord",
        back_populates="school",
        lazy="noload",
    )
    audit_logs: Mapped[list[AuditLog]] = relationship(
        "AuditLog",
        back_populates="school",
        lazy="noload",
    )
    settings: Mapped[list[SchoolSetting]] = relationship(
        "SchoolSetting",
        back_populates="school",
        lazy="noload",
    )
    config_cache: Mapped[SchoolConfigCache | None] = relationship(
        "SchoolConfigCache",
        back_populates="school",
        uselist=False,
        lazy="noload",
    )
    service_api_keys: Mapped[list[ServiceAPIKey]] = relationship(
        "ServiceAPIKey",
        back_populates="school",
        lazy="noload",
    )

    # ------------------------------------------------------------------
    # Dunder methods
    # ------------------------------------------------------------------
    def __repr__(self) -> str:
        return f"<School(school_id={self.school_id}, name={self.name!r})>"
