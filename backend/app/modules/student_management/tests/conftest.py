"""
Student Management Module — Pytest Fixtures & Factories

Provides reusable fixtures for every test layer:
  - Mock DB session
  - Current user context
  - Model factories (Student, StudentContact, StudentDocument, etc.)
  - Helper to build AsyncMock result sets

All fixtures are function-scoped by default.
"""

from __future__ import annotations

import datetime as dt
import os
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest

# ======================================================================
# 0.  Environment variables — MUST be set before any app import
# ======================================================================
os.environ.setdefault("SUPABASE_URL", "https://test.supabase.co")
os.environ.setdefault("SUPABASE_ANON_KEY", "test-anon-key")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-svc-key")
os.environ.setdefault(
    "SUPABASE_JWT_SECRET",
    "super-secret-jwt-key-for-testing-purposes-only-12345",
)
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/test_db",
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")
os.environ.setdefault("GEMINI_API_KEY", "test-gemini")
os.environ.setdefault(
    "ENCRYPTION_KEY", "MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTI=",
)
os.environ.setdefault("HMAC_SIGNING_SECRET", "test-hmac-secret")
os.environ.setdefault("ENVIRONMENT", "test")

# ── Rebuild Pydantic models that have forward references ─────────────
# StudentResponse references StudentContactResponse via TYPE_CHECKING.
# Importing the schemas __init__ makes both classes available, then
# model_rebuild() lets Pydantic resolve the deferred annotation.
from app.modules.student_management.schemas import (  # noqa: E402
    StudentContactResponse as _StudentContactResponse,
    StudentResponse as _StudentResponse,
)

_StudentResponse.model_rebuild(
    _types_namespace={"StudentContactResponse": _StudentContactResponse},
)


# ======================================================================
# 1.  MOCK INFRASTRUCTURE
# ======================================================================

@pytest.fixture()
def mock_session() -> AsyncMock:
    """
    Fully mocked ``AsyncSession``.

    Every DB call (add, commit, refresh, execute, flush) is mocked.
    ``execute`` returns an empty result-set by default.
    """
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()
    session.add_all = MagicMock()
    session.delete = MagicMock()
    session.merge = AsyncMock()
    session.get = AsyncMock(return_value=None)

    # Default execute → empty result
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_result.scalars.return_value.first.return_value = None
    mock_result.scalar_one_or_none.return_value = None
    mock_result.scalar_one.return_value = 0
    mock_result.scalar.return_value = 0
    mock_result.one_or_none.return_value = None
    mock_result.all.return_value = []
    mock_result.rowcount = 0
    session.execute = AsyncMock(return_value=mock_result)

    return session


# ======================================================================
# 2.  USER CONTEXT FIXTURE
# ======================================================================

@pytest.fixture()
def current_user() -> dict[str, Any]:
    """Fixed current_user context for all tests in this module."""
    return {
        "school_id": 1,
        "user_id": "00000000-0000-0000-0000-000000000099",
        "role": "admin",
        "email": "admin@testschool.com",
    }


# ======================================================================
# 3.  LIGHTWEIGHT ATTRIBUTE BAG  (avoids SQLAlchemy instrumentation)
# ======================================================================

class _Attr:
    """Plain attribute bag — mirrors an ORM row without touching SA."""

    def __init__(self, **kwargs: Any) -> None:
        for k, v in kwargs.items():
            setattr(self, k, v)

    def __repr__(self) -> str:  # pragma: no cover
        cls = type(self).__name__
        pairs = ", ".join(f"{k}={v!r}" for k, v in self.__dict__.items())
        return f"{cls}({pairs})"


# ======================================================================
# 4.  MODEL FACTORIES  (return ``_Attr`` instances)
# ======================================================================

def make_student(**overrides: Any) -> _Attr:
    """Build a lightweight Student-like object with sensible defaults."""
    defaults: dict[str, Any] = {
        "student_id": 1,
        "user_id": UUID("00000000-0000-0000-0000-000000000001"),
        "school_id": 1,
        "admission_number": "2025-0001",
        "roll_number": "01",
        "academic_status": "active",
        "is_active": True,
        "current_class_id": None,
        "proctor_teacher_id": None,
        "enrollment_date": dt.date(2025, 6, 1),
        "admission_class": 1,
        "previous_school": None,
        "blood_group": "O+",
        "allergies": None,
        "medical_conditions": None,
        "special_needs": None,
        "notes": None,
        "contacts": [],
        "created_at": dt.datetime(2025, 6, 1, 9, 0, 0, tzinfo=dt.timezone.utc),  # noqa: UP017
        "updated_at": dt.datetime(2025, 6, 1, 9, 0, 0, tzinfo=dt.timezone.utc),  # noqa: UP017
    }
    defaults.update(overrides)
    return _Attr(**defaults)


def make_contact(**overrides: Any) -> _Attr:
    """Build a lightweight StudentContact-like object with sensible defaults."""
    defaults: dict[str, Any] = {
        "id": 1,
        "student_id": 1,
        "profile_user_id": None,
        "name": "Rajesh Kumar",
        "phone": "9876543210",
        "email": "rajesh@example.com",
        "relationship_type": "Father",
        "is_primary_contact": True,
        "is_emergency_contact": True,
        "has_custody": True,
        "can_pickup": True,
        "custody_notes": None,
        "is_active": True,
        # StudentContactResponse schema uses str|None for timestamps
        "created_at": "2025-06-01T09:00:00+00:00",
        "updated_at": "2025-06-01T09:00:00+00:00",
    }
    defaults.update(overrides)
    return _Attr(**defaults)


def make_document(**overrides: Any) -> _Attr:
    """Build a lightweight StudentDocument-like object with sensible defaults."""
    defaults: dict[str, Any] = {
        "id": 1,
        "student_id": 1,
        "school_id": 1,
        "document_type": "aadhaar",
        "document_name": "aadhaar_front.jpg",
        "storage_path": "school-1/students/1/docs/aadhaar/test.jpg",
        "file_size_bytes": 102400,
        "mime_type": "image/jpeg",
        "is_verified": False,
        "verified_by": None,
        "verified_at": None,
        "is_encrypted": False,
        "encryption_key_id": None,
        "uploaded_by": "00000000-0000-0000-0000-000000000099",
        "uploaded_at": dt.datetime(2025, 6, 1, 9, 0, 0, tzinfo=dt.timezone.utc),  # noqa: UP017
        "notes": None,
    }
    defaults.update(overrides)
    return _Attr(**defaults)


def make_class_history(**overrides: Any) -> _Attr:
    """Build a lightweight ClassHistory-like object with sensible defaults."""
    defaults: dict[str, Any] = {
        "id": 1,
        "student_id": 1,
        "school_id": 1,
        "class_id": 10,
        "academic_year_id": 5,
        "moved_from_class_id": None,
        "moved_at": dt.datetime(2025, 6, 1, 9, 0, 0, tzinfo=dt.timezone.utc),  # noqa: UP017
        "reason": "initial_enrollment",
        "notes": None,
        "is_current": True,
        "created_by": UUID("00000000-0000-0000-0000-000000000099"),
    }
    defaults.update(overrides)
    return _Attr(**defaults)


def make_measurement(**overrides: Any) -> _Attr:
    """Build a lightweight StudentMeasurement-like object with sensible defaults."""
    defaults: dict[str, Any] = {
        "id": 1,
        "student_id": 1,
        "school_id": 1,
        "shirt_size": "M",
        "trouser_skirt_size": "32",
        "shoe_size": "7",
        "measured_date": dt.date(2025, 6, 1),
        "updated_at": dt.datetime(2025, 6, 1, 9, 0, 0, tzinfo=dt.timezone.utc),  # noqa: UP017
    }
    defaults.update(overrides)
    return _Attr(**defaults)


def make_achievement(**overrides: Any) -> _Attr:
    """Build a lightweight StudentAchievement-like object with sensible defaults."""
    defaults: dict[str, Any] = {
        "id": 1,
        "student_id": 1,
        "school_id": 1,
        "academic_year_id": 5,
        "title": "Science Fair Winner",
        "description": "First place in regional science fair",
        "achievement_type": "academic",
        "date_awarded": dt.date(2025, 8, 15),
        "points_awarded": 10,
        "is_verified": True,
        "awarded_by_user_id": UUID("00000000-0000-0000-0000-000000000099"),
        "created_at": dt.datetime(2025, 8, 15, 9, 0, 0, tzinfo=dt.timezone.utc),  # noqa: UP017
        "updated_at": dt.datetime(2025, 8, 15, 9, 0, 0, tzinfo=dt.timezone.utc),  # noqa: UP017
        "category_id": None,
        "certificate_issued": False,
        "certificate_number": None,
        "certificate_url": None,
    }
    defaults.update(overrides)
    return _Attr(**defaults)


# ======================================================================
# 5.  ASYNC RESULT BUILDER
# ======================================================================

def mock_execute_result(
    *,
    scalars_all: list | None = None,
    scalars_first: Any = None,
    scalar_one_or_none: Any = None,
    scalar_one: Any = None,
    scalar: Any = 0,
    all_rows: list | None = None,
    one_or_none: Any = None,
    rowcount: int = 0,
) -> MagicMock:
    """Build a ``session.execute()`` return value."""
    result = MagicMock()
    result.scalars.return_value.all.return_value = scalars_all or []
    result.scalars.return_value.first.return_value = scalars_first
    result.scalar_one_or_none.return_value = scalar_one_or_none
    result.scalar_one.return_value = scalar_one if scalar_one is not None else scalar
    result.scalar.return_value = scalar
    result.all.return_value = all_rows or []
    result.one_or_none.return_value = one_or_none
    result.rowcount = rowcount
    return result
