"""
HR Module — Pytest Fixtures & Factories

Mirrors the Core module conftest pattern:
  - Environment bootstrap (before any app import)
  - Fully mocked AsyncSession
  - current_user builders
  - ORM object factories (lightweight _Attr bags)
  - mock_execute_result helper
"""

from __future__ import annotations

import datetime as dt
import os
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest

# ======================================================================
# 0.  Environment variables — MUST be set before any app import
# ======================================================================
_test_db_url = os.environ.get("TEST_DATABASE_URL", "")
if _test_db_url:
    os.environ["DATABASE_URL"] = _test_db_url

os.environ.setdefault("SUPABASE_URL", "https://test.supabase.co")
os.environ.setdefault(
    "SUPABASE_JWT_SECRET",
    "test-jwt-secret-minimum-32-chars-long-xxx",
)
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/test_hr",
)
os.environ.setdefault("REDIS_URL", "redis://localhost:6380/0")
os.environ.setdefault(
    "ENCRYPTION_KEY", "MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTI="
)
os.environ.setdefault("HMAC_SIGNING_SECRET", "test-hmac-secret")
os.environ.setdefault("ENVIRONMENT", "test")


# ======================================================================
# 1.  MOCK INFRASTRUCTURE
# ======================================================================


@pytest.fixture()
def mock_session() -> AsyncMock:
    """Fully mocked ``AsyncSession``."""
    session = AsyncMock()
    session.commit = AsyncMock()
    session.rollback = AsyncMock()
    session.close = AsyncMock()
    session.flush = AsyncMock()
    session.refresh = AsyncMock()
    session.add = MagicMock()
    session.add_all = AsyncMock()
    session.delete = AsyncMock()
    session.merge = AsyncMock()
    session.get = AsyncMock(return_value=None)

    # Default execute → empty result
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_result.scalars.return_value.first.return_value = None
    mock_result.scalars.return_value.unique.return_value.all.return_value = []
    mock_result.scalar_one_or_none.return_value = None
    mock_result.scalar_one.return_value = 0
    mock_result.scalar.return_value = 0
    mock_result.rowcount = 0
    session.execute = AsyncMock(return_value=mock_result)

    return session


# ======================================================================
# 2.  USER CONTEXT FACTORIES
# ======================================================================


def make_user(
    *,
    user_id: str | None = None,
    school_id: int = 42,
    role: str = "admin",
    email: str = "admin@school.com",
    is_active: bool = True,
) -> dict[str, Any]:
    """Build a ``current_user`` dict."""
    return {
        "user_id": user_id or str(uuid4()),
        "email": email,
        "school_id": school_id,
        "role": role,
        "is_active": is_active,
    }


@pytest.fixture()
def admin_user() -> dict[str, Any]:
    return make_user(role="admin", school_id=42)


@pytest.fixture()
def staff_user() -> dict[str, Any]:
    return make_user(role="teacher", school_id=42, email="teacher@school.com")


@pytest.fixture()
def other_school_user() -> dict[str, Any]:
    return make_user(role="admin", school_id=999, email="hacker@other-school.com")


# ======================================================================
# 3.  Lightweight attribute-bag (matches Core conftest _Attr)
# ======================================================================


class _Attr:
    """Lightweight attribute-bag that behaves like an ORM instance."""

    def __init__(self, **kwargs: Any) -> None:
        for k, v in kwargs.items():
            setattr(self, k, v)

    def __repr__(self) -> str:
        cls = type(self).__name__
        pairs = ", ".join(f"{k}={v!r}" for k, v in self.__dict__.items())
        return f"{cls}({pairs})"


# ======================================================================
# 4.  ORM MODEL FACTORIES
# ======================================================================


def make_teacher(
    *,
    teacher_id: int = 1,
    school_id: int = 42,
    user_id: UUID | None = None,
    is_active: bool = True,
    is_deleted: bool = False,
    employment_status_id: int | None = None,
    subjects: list | None = None,
    employment_status: Any = None,
) -> _Attr:
    return _Attr(
        teacher_id=teacher_id,
        school_id=school_id,
        user_id=user_id or uuid4(),
        is_active=is_active,
        is_deleted=is_deleted,
        employment_status_id=employment_status_id,
        subjects=subjects or [],
        employment_status=employment_status,
    )


def make_employment_status(
    *,
    status_id: int = 1,
    school_id: int = 42,
    status_name: str = "Full-time",
    is_active: bool = True,
    description: str | None = None,
) -> _Attr:
    return _Attr(
        status_id=status_id,
        school_id=school_id,
        status_name=status_name,
        is_active=is_active,
        description=description,
    )


def make_teacher_subject(
    *,
    id: int = 10,
    teacher_id: int = 1,
    subject_id: int = 5,
    is_primary: bool = False,
    proficiency_level: str = "expert",
    years_teaching_subject: int = 3,
    certification_number: str | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        teacher_id=teacher_id,
        subject_id=subject_id,
        is_primary=is_primary,
        proficiency_level=proficiency_level,
        years_teaching_subject=years_teaching_subject,
        certification_number=certification_number,
    )


def make_shift(
    *,
    id: int = 1,
    school_id: int = 42,
    shift_name: str = "Morning",
    start_time: dt.time = dt.time(8, 0),
    end_time: dt.time = dt.time(16, 0),
    grace_period_minutes: int = 10,
    half_day_late_minutes: int = 240,
    is_default: bool = True,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        shift_name=shift_name,
        start_time=start_time,
        end_time=end_time,
        grace_period_minutes=grace_period_minutes,
        half_day_late_minutes=half_day_late_minutes,
        is_default=is_default,
    )


def make_shift_assignment(
    *,
    school_id: int = 42,
    user_id: UUID | None = None,
    shift_id: int = 1,
    shift: _Attr | None = None,
) -> _Attr:
    default_shift = shift or make_shift()
    return _Attr(
        school_id=school_id,
        user_id=user_id or uuid4(),
        shift_id=shift_id,
        shift=default_shift,
    )


def make_attendance(
    *,
    id: int = 1,
    school_id: int = 42,
    user_id: UUID | None = None,
    attendance_date: dt.date | None = None,
    status: str = "present",
    check_in_time: dt.datetime | None = None,
    check_out_time: dt.datetime | None = None,
    is_late: bool = False,
    late_minutes: int = 0,
    work_duration_minutes: int | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        user_id=user_id or uuid4(),
        attendance_date=attendance_date or dt.date.today(),
        status=status,
        check_in_time=check_in_time,
        check_out_time=check_out_time,
        is_late=is_late,
        late_minutes=late_minutes,
        work_duration_minutes=work_duration_minutes,
    )


def make_leave(
    *,
    id: int = 1,
    school_id: int = 42,
    user_id: UUID | None = None,
    status: str = "pending",
    start_date: dt.date | None = None,
    end_date: dt.date | None = None,
    leave_type: str = "sick",
    reason: str | None = None,
    approved_by: UUID | None = None,
    approved_at: dt.datetime | None = None,
    created_at: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        user_id=user_id or uuid4(),
        status=status,
        start_date=start_date or dt.date.today(),
        end_date=end_date or dt.date.today(),
        leave_type=leave_type,
        reason=reason,
        approved_by=approved_by,
        approved_at=approved_at,
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
    )


def make_feedback_cycle(
    *,
    id: int = 1,
    school_id: int = 42,
    cycle_name: str = "Q1 2026",
    is_active: bool = True,
    start_date: dt.date | None = None,
    end_date: dt.date | None = None,
    created_at: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        cycle_name=cycle_name,
        is_active=is_active,
        start_date=start_date or dt.date(2026, 1, 1),
        end_date=end_date or dt.date(2026, 3, 31),
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
    )


def make_feedback(
    *,
    id: int = 1,
    school_id: int = 42,
    cycle_id: int = 1,
    reviewee_id: UUID | None = None,
    reviewer_id: UUID | None = None,
    feedback_type: str = "peer",
    ratings: dict | None = None,
    qualitative_feedback: str | None = "Good work",
    is_submitted: bool = True,
    submitted_at: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        cycle_id=cycle_id,
        reviewee_id=reviewee_id or uuid4(),
        reviewer_id=reviewer_id or uuid4(),
        feedback_type=feedback_type,
        ratings=ratings or {"teaching": 4},
        qualitative_feedback=qualitative_feedback,
        is_submitted=is_submitted,
        submitted_at=submitted_at or dt.datetime.now(dt.timezone.utc),
    )


def make_wall_post(
    *,
    id: int = 1,
    school_id: int = 42,
    posted_by: str | UUID | None = None,
    is_pinned: bool = False,
    visibility: str = "all",
    content: str = "Hello staff!",
    comments: list | None = None,
    posted_at: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        posted_by=posted_by or str(uuid4()),
        is_pinned=is_pinned,
        visibility=visibility,
        content=content,
        comments=comments or [],
        posted_at=posted_at or dt.datetime.now(dt.timezone.utc),
    )


def make_task(
    *,
    id: int = 1,
    school_id: int = 42,
    assigned_to: str | UUID | None = None,
    assigned_by: str | UUID | None = None,
    status: str = "assigned",
    completed_at: dt.datetime | None = None,
    title: str = "Grade papers",
    description: str | None = None,
    priority: str = "medium",
    due_date: dt.date | None = None,
    created_at: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        assigned_to=assigned_to or str(uuid4()),
        assigned_by=assigned_by or str(uuid4()),
        status=status,
        completed_at=completed_at,
        title=title,
        description=description,
        priority=priority,
        due_date=due_date,
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
    )


def make_inventory_assignment(
    *,
    id: int = 1,
    school_id: int = 42,
    status: str = "assigned",
    return_date: dt.date | None = None,
    user_id: UUID | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        status=status,
        return_date=return_date,
        user_id=user_id or uuid4(),
    )


def make_biometric_device(
    *,
    id: int = 1,
    school_id: int = 42,
    device_name: str = "Main Gate",
    last_sync_at: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        device_name=device_name,
        last_sync_at=last_sync_at,
    )


def make_late_arrival(
    *,
    id: int = 1,
    school_id: int = 42,
    is_excused: bool = False,
    reason: str | None = None,
    user_id: UUID | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        is_excused=is_excused,
        reason=reason,
        user_id=user_id or uuid4(),
    )


def make_development_activity(
    *,
    id: int = 1,
    school_id: int = 42,
    user_id: UUID | None = None,
    activity_type: str = "workshop",
    created_at: dt.datetime | None = None,
) -> _Attr:
    return _Attr(
        id=id,
        school_id=school_id,
        user_id=user_id or uuid4(),
        activity_type=activity_type,
        created_at=created_at or dt.datetime.now(dt.timezone.utc),
    )


# ======================================================================
# 5.  ASYNC RESULT BUILDER
# ======================================================================


def mock_execute_result(
    *,
    scalars_all: list | None = None,
    scalars_first: Any = None,
    scalars_unique_all: list | None = None,
    scalar_one_or_none: Any = None,
    scalar_one: Any = None,
    scalar: Any = 0,
    rowcount: int = 0,
) -> MagicMock:
    """Build a ``session.execute()`` return value."""
    result = MagicMock()
    result.scalars.return_value.all.return_value = scalars_all or []
    result.scalars.return_value.first.return_value = scalars_first
    result.scalars.return_value.unique.return_value.all.return_value = (
        scalars_unique_all or []
    )
    result.scalar_one_or_none.return_value = scalar_one_or_none
    result.scalar_one.return_value = (
        scalar_one if scalar_one is not None else scalar
    )
    result.scalar.return_value = scalar
    result.rowcount = rowcount
    return result
