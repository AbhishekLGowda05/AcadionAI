"""
Service API Key Model — Encrypted Key Vault

Stores encrypted API keys for external services (OpenRouter, Razorpay,
SMS gateways, WhatsApp, etc.).  Keys are encrypted at rest using the
infrastructure encryption module.

Key rotation is supported via ``active_key`` / ``previous_key`` columns
and a configurable ``rotation_schedule_days``.
"""

from __future__ import annotations

import datetime as dt
from typing import TYPE_CHECKING
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, LargeBinary, String, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.modules.core.models.school import School


class ServiceAPIKey(Base):
    """
    Encrypted storage for third-party API keys.

    Attributes
    ----------
    id : int
        Auto-incrementing primary key.
    school_id : int | None
        FK → ``schools.school_id``.  NULL for platform-wide keys.
    key_name : str
        Human-readable key label.
    key_type : str
        CHECK-constrained service type.
    api_key_encrypted : bytes
        AES-encrypted API key.
    api_secret_encrypted : bytes | None
        AES-encrypted API secret (if applicable).
    webhook_secret_encrypted : bytes | None
        AES-encrypted webhook signing secret.
    active_key : bytes
        Currently active encryption envelope.
    previous_key : bytes | None
        Previous envelope — allows graceful rotation.
    is_active : bool
        Whether this key is currently in use.
    last_rotated_at : datetime
        When the key was last rotated.
    rotation_schedule_days : int
        How often to rotate (default 90).
    created_at, updated_at : datetime
        Row timestamps.
    created_by : UUID | None
        FK → ``profiles.user_id``.
    """

    __tablename__ = "service_api_keys"

    id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
        autoincrement=True,
    )
    school_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("schools.school_id"),
        nullable=True,
        index=True,
        comment="NULL for platform-wide keys",
    )
    key_name: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment="Human-readable key label",
    )
    key_type: Mapped[str] = mapped_column(
        String,
        nullable=False,
        comment=(
            "CHECK: openrouter | openai | anthropic | razorpay | "
            "sms_gateway | whatsapp | internal_agent | hmac_signing"
        ),
    )

    # ------------------------------------------------------------------
    # Encrypted payloads
    # ------------------------------------------------------------------
    api_key_encrypted: Mapped[bytes] = mapped_column(
        LargeBinary, nullable=False,
    )
    api_secret_encrypted: Mapped[bytes | None] = mapped_column(
        LargeBinary, nullable=True,
    )
    webhook_secret_encrypted: Mapped[bytes | None] = mapped_column(
        LargeBinary, nullable=True,
    )
    active_key: Mapped[bytes] = mapped_column(
        LargeBinary,
        nullable=False,
        comment="Currently active encryption envelope",
    )
    previous_key: Mapped[bytes | None] = mapped_column(
        LargeBinary, nullable=True,
        comment="Previous envelope for graceful key rotation",
    )

    # ------------------------------------------------------------------
    # Rotation metadata
    # ------------------------------------------------------------------
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        server_default="true",
    )
    last_rotated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    rotation_schedule_days: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        server_default="90",
        comment="Auto-rotation interval in days",
    )

    # ------------------------------------------------------------------
    # Timestamps
    # ------------------------------------------------------------------
    created_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    created_by: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("profiles.user_id"),
        nullable=True,
    )

    # ------------------------------------------------------------------
    # Relationships
    # ------------------------------------------------------------------
    school: Mapped[School | None] = relationship(
        "School",
        back_populates="service_api_keys",
        lazy="noload",
    )

    def __repr__(self) -> str:
        return (
            f"<ServiceAPIKey(id={self.id}, key_name={self.key_name!r}, "
            f"key_type={self.key_type!r})>"
        )
