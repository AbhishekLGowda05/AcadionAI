"""
PUC Module — Pytest Fixtures & Factories

Mirrors the HR module conftest pattern:
  - Environment bootstrap (before any app import)
  - Fully mocked AsyncSession
  - current_user builders
  - ORM object factories (lightweight _Attr bags)
  - mock_execute_result helper
"""

from __future__ import annotations

import datetime as dt
import os
from decimal import Decimal
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import UUID, uuid4

import pytest

# ======================================================================
# 0.  Environment variables — MUST be set before any app import
#
#     Use direct assignment (not setdefault) so these values always win,
#     even if a .env file was loaded earlier by some other mechanism.
#     All values are safe dummies — no real external connections are made.
# ======================================================================
os.environ["SUPABASE_URL"] = "https://test.supabase.co"
os.environ["SUPABASE_ANON_KEY"] = "test-anon-key"
os.environ["SUPABASE_SERVICE_ROLE_KEY"] = "test-service-role-key"
os.environ["SUPABASE_JWT_SECRET"] = "test-jwt-secret-that-is-at-least-32-characters-long"
os.environ["DATABASE_URL"] = "postgresql+asyncpg://test:test@localhost:5432/testdb"
os.environ["REDIS_URL"] = "redis://localhost:6379"
# 32-byte Fernet-compatible key (base64url, 44 chars with padding)
os.environ["ENCRYPTION_KEY"] = "MTIzNDU2Nzg5MDEyMzQ1Njc4OTAxMjM0NTY3ODkwMTI="
os.environ["HMAC_SIGNING_SECRET"] = "test-hmac-signing-secret-at-least-32-chars!!"
os.environ["GEMINI_API_KEY"] = "test-gemini-key"
# APP_ENV must be one of: development | staging | production (not "test")
os.environ["APP_ENV"] = "development"
os.environ["ENVIRONMENT"] = "test"


# ======================================================================
# 1.  Shared constants
# ======================================================================
SCHOOL_ID = 42
ACTOR_ID = UUID("aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee")
ACADEMIC_YEAR_ID = 1
STUDENT_ID = 1
SUBJECT_IDS = [101, 102, 103, 104, 105, 106]


# ======================================================================
# 2.  Mock infrastructure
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
# 3.  User context factories
# ======================================================================


def make_user(
    *,
    user_id: str | None = None,
    school_id: int = SCHOOL_ID,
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
    return make_user(role="admin", school_id=SCHOOL_ID)


@pytest.fixture()
def staff_user() -> dict[str, Any]:
    return make_user(role="teacher", school_id=SCHOOL_ID, email="teacher@school.com")


@pytest.fixture()
def other_school_user() -> dict[str, Any]:
    return make_user(role="admin", school_id=999, email="hacker@other-school.com")


# ======================================================================
# 4.  Lightweight attribute-bag (matches Core/HR conftest _Attr)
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
# 5.  ORM model factories
# ======================================================================

_NOW = dt.datetime.now(dt.timezone.utc)


def make_combination(
    *,
    id: int = 1,
    school_id: int = SCHOOL_ID,
    academic_year_id: int = ACADEMIC_YEAR_ID,
    stream_id: int = 1,
    code: str = "PCMC",
    name: str = "Physics Chemistry Maths Computer Science",
    is_sanctioned: bool = True,
    max_students: int | None = None,
    is_active: bool = True,
    combination_subjects: list | None = None,
    created_at: dt.datetime = _NOW,
    updated_at: dt.datetime = _NOW,
    **overrides: Any,
) -> _Attr:
    data = dict(
        id=id,
        school_id=school_id,
        academic_year_id=academic_year_id,
        stream_id=stream_id,
        code=code,
        name=name,
        is_sanctioned=is_sanctioned,
        max_students=max_students,
        is_active=is_active,
        combination_subjects=combination_subjects or [],
        created_at=created_at,
        updated_at=updated_at,
    )
    data.update(overrides)
    return _Attr(**data)


def make_combination_subject(
    *,
    id: int = 1,
    combination_id: int = 1,
    subject_id: int = 101,
    part: str = "part_ii",
    subject_role: str = "optional_1",
    has_practical: bool = False,
    theory_max_marks: Decimal = Decimal("70.00"),
    practical_max_marks: Decimal | None = None,
    ia_max_marks: Decimal = Decimal("20.00"),
    periods_per_week: int = 5,
    created_at: dt.datetime = _NOW,
    **overrides: Any,
) -> _Attr:
    data = dict(
        id=id,
        combination_id=combination_id,
        subject_id=subject_id,
        part=part,
        subject_role=subject_role,
        has_practical=has_practical,
        theory_max_marks=theory_max_marks,
        practical_max_marks=practical_max_marks,
        ia_max_marks=ia_max_marks,
        periods_per_week=periods_per_week,
        created_at=created_at,
    )
    data.update(overrides)
    return _Attr(**data)


def make_student_subject(
    *,
    id: int = 1,
    school_id: int = SCHOOL_ID,
    student_id: int = STUDENT_ID,
    academic_year_id: int = ACADEMIC_YEAR_ID,
    combination_id: int = 1,
    subject_id: int = 101,
    subject_role: str = "optional_1",
    is_active: bool = True,
    enrolled_at: dt.datetime = _NOW,
    withdrawn_at: dt.datetime | None = None,
    subject: Any = None,
    **overrides: Any,
) -> _Attr:
    data = dict(
        id=id,
        school_id=school_id,
        student_id=student_id,
        academic_year_id=academic_year_id,
        combination_id=combination_id,
        subject_id=subject_id,
        subject_role=subject_role,
        is_active=is_active,
        enrolled_at=enrolled_at,
        withdrawn_at=withdrawn_at,
        subject=subject,
    )
    data.update(overrides)
    return _Attr(**data)


def make_offering(
    *,
    id: int = 1,
    school_id: int = SCHOOL_ID,
    academic_year_id: int = ACADEMIC_YEAR_ID,
    subject_id: int = 101,
    teacher_id: int = 10,
    offering_type: str = "theory",
    group_name: str | None = "Section A",
    group_code: str | None = "SEC-A",
    room_number: str | None = "R101",
    max_students: int | None = None,
    is_active: bool = True,
    created_at: dt.datetime = _NOW,
    updated_at: dt.datetime = _NOW,
    enrolled_students: list | None = None,
    **overrides: Any,
) -> _Attr:
    data = dict(
        id=id,
        school_id=school_id,
        academic_year_id=academic_year_id,
        subject_id=subject_id,
        teacher_id=teacher_id,
        offering_type=offering_type,
        group_name=group_name,
        group_code=group_code,
        room_number=room_number,
        max_students=max_students,
        is_active=is_active,
        created_at=created_at,
        updated_at=updated_at,
        enrolled_students=enrolled_students or [],
    )
    data.update(overrides)
    return _Attr(**data)


def make_offering_student(
    *,
    id: int = 1,
    offering_id: int = 1,
    student_id: int = STUDENT_ID,
    school_id: int = SCHOOL_ID,
    subject_id: int = 101,
    academic_year_id: int = ACADEMIC_YEAR_ID,
    is_active: bool = True,
    enrolled_at: dt.datetime = _NOW,
    **overrides: Any,
) -> _Attr:
    data = dict(
        id=id,
        offering_id=offering_id,
        student_id=student_id,
        school_id=school_id,
        subject_id=subject_id,
        academic_year_id=academic_year_id,
        is_active=is_active,
        enrolled_at=enrolled_at,
    )
    data.update(overrides)
    return _Attr(**data)


def make_schedule(
    *,
    id: int = 1,
    school_id: int = SCHOOL_ID,
    academic_year_id: int = ACADEMIC_YEAR_ID,
    offering_id: int = 1,
    day_of_week: int = 0,
    period_number: int = 1,
    start_time: dt.time | None = dt.time(9, 0),
    end_time: dt.time | None = dt.time(9, 45),
    room_number: str | None = "R101",
    is_active: bool = True,
    created_at: dt.datetime = _NOW,
    updated_at: dt.datetime = _NOW,
    offering: Any = None,
    **overrides: Any,
) -> _Attr:
    data = dict(
        id=id,
        school_id=school_id,
        academic_year_id=academic_year_id,
        offering_id=offering_id,
        day_of_week=day_of_week,
        period_number=period_number,
        start_time=start_time,
        end_time=end_time,
        room_number=room_number,
        is_active=is_active,
        created_at=created_at,
        updated_at=updated_at,
        offering=offering,
    )
    data.update(overrides)
    return _Attr(**data)


def make_session(
    *,
    id: int = 1,
    school_id: int = SCHOOL_ID,
    offering_id: int = 1,
    session_date: dt.date | None = None,
    period_number: int = 1,
    session_type: str = "theory",
    start_time: dt.time | None = dt.time(9, 0),
    end_time: dt.time | None = dt.time(9, 45),
    topic: str | None = None,
    conducted_by: UUID | None = None,
    is_cancelled: bool = False,
    created_at: dt.datetime = _NOW,
    **overrides: Any,
) -> _Attr:
    data = dict(
        id=id,
        school_id=school_id,
        offering_id=offering_id,
        session_date=session_date or dt.date.today(),
        period_number=period_number,
        session_type=session_type,
        start_time=start_time,
        end_time=end_time,
        topic=topic,
        conducted_by=conducted_by,
        is_cancelled=is_cancelled,
        created_at=created_at,
    )
    data.update(overrides)
    return _Attr(**data)


def make_attendance(
    *,
    id: int = 1,
    school_id: int = SCHOOL_ID,
    student_id: int = STUDENT_ID,
    session_id: int = 1,
    subject_id: int = 101,
    offering_id: int = 1,
    attendance_date: dt.date | None = None,
    status: str = "present",
    session_type: str = "theory",
    is_cascade: bool = False,
    cascade_source: str | None = None,
    recorded_by: UUID | None = None,
    created_at: dt.datetime = _NOW,
    updated_at: dt.datetime = _NOW,
    **overrides: Any,
) -> _Attr:
    data = dict(
        id=id,
        school_id=school_id,
        student_id=student_id,
        session_id=session_id,
        subject_id=subject_id,
        offering_id=offering_id,
        attendance_date=attendance_date or dt.date.today(),
        status=status,
        session_type=session_type,
        is_cascade=is_cascade,
        cascade_source=cascade_source,
        recorded_by=recorded_by,
        created_at=created_at,
        updated_at=updated_at,
    )
    data.update(overrides)
    return _Attr(**data)


def make_ia_config(
    *,
    id: int = 1,
    school_id: int = SCHOOL_ID,
    academic_year_id: int = ACADEMIC_YEAR_ID,
    subject_id: int | None = None,
    component_key: str = "test_1",
    display_name: str = "Unit Test 1",
    max_marks: Decimal = Decimal("25.00"),
    weightage: Decimal = Decimal("10.00"),
    display_order: int = 1,
    is_active: bool = True,
    created_at: dt.datetime = _NOW,
    updated_at: dt.datetime = _NOW,
    **overrides: Any,
) -> _Attr:
    data = dict(
        id=id,
        school_id=school_id,
        academic_year_id=academic_year_id,
        subject_id=subject_id,
        component_key=component_key,
        display_name=display_name,
        max_marks=max_marks,
        weightage=weightage,
        display_order=display_order,
        is_active=is_active,
        created_at=created_at,
        updated_at=updated_at,
    )
    data.update(overrides)
    return _Attr(**data)


def make_internal_assessment(
    *,
    id: int = 1,
    school_id: int = SCHOOL_ID,
    student_id: int = STUDENT_ID,
    academic_year_id: int = ACADEMIC_YEAR_ID,
    subject_id: int = 101,
    component_key: str = "test_1",
    max_marks: Decimal = Decimal("25.00"),
    marks_obtained: Decimal | None = Decimal("20.00"),
    assessment_date: dt.date | None = None,
    assessed_by: UUID | None = None,
    remarks: str | None = None,
    is_locked: bool = False,
    last_modified_by: UUID | None = None,
    change_log: list | None = None,
    created_at: dt.datetime = _NOW,
    updated_at: dt.datetime = _NOW,
    **overrides: Any,
) -> _Attr:
    data = dict(
        id=id,
        school_id=school_id,
        student_id=student_id,
        academic_year_id=academic_year_id,
        subject_id=subject_id,
        component_key=component_key,
        max_marks=max_marks,
        marks_obtained=marks_obtained,
        assessment_date=assessment_date,
        assessed_by=assessed_by,
        remarks=remarks,
        is_locked=is_locked,
        last_modified_by=last_modified_by,
        change_log=change_log or [],
        created_at=created_at,
        updated_at=updated_at,
    )
    data.update(overrides)
    return _Attr(**data)


def make_eligibility_snapshot(
    *,
    id: int = 1,
    school_id: int = SCHOOL_ID,
    student_id: int = STUDENT_ID,
    academic_year_id: int = ACADEMIC_YEAR_ID,
    subject_id: int = 101,
    snapshot_date: dt.date | None = None,
    total_theory_sessions: int = 20,
    attended_theory_sessions: int = 18,
    theory_attendance_pct: Decimal = Decimal("90.00"),
    total_practical_sessions: int | None = None,
    attended_practical_sessions: int | None = None,
    practical_attendance_pct: Decimal | None = None,
    ia_marks_frozen: Decimal | None = Decimal("16.00"),
    is_eligible: bool = True,
    ineligibility_reason: str | None = None,
    created_at: dt.datetime = _NOW,
    **overrides: Any,
) -> _Attr:
    data = dict(
        id=id,
        school_id=school_id,
        student_id=student_id,
        academic_year_id=academic_year_id,
        subject_id=subject_id,
        snapshot_date=snapshot_date or dt.date.today(),
        total_theory_sessions=total_theory_sessions,
        attended_theory_sessions=attended_theory_sessions,
        theory_attendance_pct=theory_attendance_pct,
        total_practical_sessions=total_practical_sessions,
        attended_practical_sessions=attended_practical_sessions,
        practical_attendance_pct=practical_attendance_pct,
        ia_marks_frozen=ia_marks_frozen,
        is_eligible=is_eligible,
        ineligibility_reason=ineligibility_reason,
        created_at=created_at,
    )
    data.update(overrides)
    return _Attr(**data)


def make_board_exam_attempt(
    *,
    id: int = 1,
    school_id: int = SCHOOL_ID,
    student_id: int = STUDENT_ID,
    academic_year_id: int = ACADEMIC_YEAR_ID,
    subject_id: int = 101,
    puc_year: int = 1,
    attempt_number: int = 1,
    theory_marks: Decimal | None = Decimal("55.00"),
    theory_max: Decimal = Decimal("70.00"),
    practical_marks: Decimal | None = None,
    practical_max: Decimal | None = None,
    ia_marks: Decimal | None = Decimal("16.00"),
    ia_max: Decimal = Decimal("20.00"),
    total_marks: Decimal = Decimal("71.00"),
    total_max: Decimal = Decimal("90.00"),
    is_pass: bool | None = True,
    result_date: dt.date | None = None,
    hall_ticket_no: str | None = None,
    is_best_attempt: bool = True,
    created_at: dt.datetime = _NOW,
    updated_at: dt.datetime = _NOW,
    **overrides: Any,
) -> _Attr:
    data = dict(
        id=id,
        school_id=school_id,
        student_id=student_id,
        academic_year_id=academic_year_id,
        subject_id=subject_id,
        puc_year=puc_year,
        attempt_number=attempt_number,
        theory_marks=theory_marks,
        theory_max=theory_max,
        practical_marks=practical_marks,
        practical_max=practical_max,
        ia_marks=ia_marks,
        ia_max=ia_max,
        total_marks=total_marks,
        total_max=total_max,
        is_pass=is_pass,
        result_date=result_date,
        hall_ticket_no=hall_ticket_no,
        is_best_attempt=is_best_attempt,
        created_at=created_at,
        updated_at=updated_at,
    )
    data.update(overrides)
    return _Attr(**data)


# ======================================================================
# 6.  Async result builder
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
