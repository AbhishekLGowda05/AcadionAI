"""PUC Attendance Service — Unit Tests.

Tests all branches of PucAttendanceService (Step 15) and
PucCascadeAttendanceService (Step 16) using a fully mocked AsyncSession.
Repos are replaced on the service instance after construction so __slots__
assignment works without subclassing.

Coverage:
    PucAttendanceService
        mark_attendance     — insert success, upgrade cascade→manual,
                              update existing manual, cancelled session,
                              date mismatch, student not in offering,
                              inactive membership
        bulk_mark_attendance — inserts new records, updates existing,
                               skips non-roster students, cancelled session
        get_attendance_by_session — returns list
        get_student_summary       — returns correct counts

    PucCascadeAttendanceService
        cascade_daily_to_subject — inserts new, skips manual, updates
                                   changed cascade, no memberships, no sessions
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock, call

import pytest

from app.core.exceptions import InvalidDataError, ResourceNotFoundError
from app.modules.puc.schemas.attendance import (
    BulkAttendanceCreate,
    SubjectAttendanceCreate,
    SubjectAttendanceResponse,
)
from app.modules.puc.services.attendance_service import (
    PucAttendanceService,
    PucCascadeAttendanceService,
)

from .conftest import (
    ACADEMIC_YEAR_ID,
    ACTOR_ID,
    SCHOOL_ID,
    STUDENT_ID,
    _Attr,
    make_attendance,
    make_offering,
    make_offering_student,
    make_session,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_DATE = dt.date(2026, 1, 5)
_MISMATCH_DATE = dt.date(2026, 1, 6)


def _make_payload(**overrides) -> SubjectAttendanceCreate:
    """Build a canonical SubjectAttendanceCreate payload."""
    defaults = dict(
        student_id=STUDENT_ID,
        session_id=1,
        subject_id=101,
        offering_id=1,
        attendance_date=_DATE,
        status="present",
        session_type="theory",
    )
    defaults.update(overrides)
    return SubjectAttendanceCreate(**defaults)


def _make_bulk_payload(records: list[SubjectAttendanceCreate], **overrides) -> BulkAttendanceCreate:
    """Build a canonical BulkAttendanceCreate payload."""
    defaults = dict(
        session_id=1,
        offering_id=1,
        subject_id=101,
        attendance_date=_DATE,
        records=records,
    )
    defaults.update(overrides)
    return BulkAttendanceCreate(**defaults)


# ===========================================================================
# TestPucAttendanceService
# ===========================================================================


class TestPucAttendanceService:

    # ------------------------------------------------------------------
    # mark_attendance
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_mark_attendance_insert_success(self, mock_session):
        """No existing record → INSERT; result reflects inserted row."""
        svc = PucAttendanceService(mock_session)
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()
        svc.attendance_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        session_obj = make_session(id=1, session_date=_DATE, is_cancelled=False, offering_id=1)
        svc.session_repo.get_by_id = AsyncMock(return_value=session_obj)
        svc.offering_student_repo.get_by_offering_student = AsyncMock(
            return_value=make_offering_student(is_active=True)
        )
        svc.attendance_repo.get_by_student_and_session = AsyncMock(return_value=None)
        svc.attendance_repo.create = AsyncMock(
            return_value=make_attendance(
                id=1, status="present", is_cascade=False,
                attendance_date=_DATE,
            )
        )

        payload = _make_payload(attendance_date=_DATE, status="present")
        result = await svc.mark_attendance(SCHOOL_ID, payload, ACTOR_ID)

        assert result.id == 1
        assert result.status == "present"
        assert result.is_cascade is False
        mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_mark_attendance_upgrades_cascade_to_manual(self, mock_session):
        """Existing cascade record → upgraded to manual; is_cascade cleared."""
        svc = PucAttendanceService(mock_session)
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()
        svc.attendance_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        session_obj = make_session(id=1, session_date=_DATE, is_cancelled=False, offering_id=1)
        svc.session_repo.get_by_id = AsyncMock(return_value=session_obj)
        svc.offering_student_repo.get_by_offering_student = AsyncMock(
            return_value=make_offering_student(is_active=True)
        )

        existing = make_attendance(id=5, status="absent", is_cascade=True)
        svc.attendance_repo.get_by_student_and_session = AsyncMock(return_value=existing)
        svc.attendance_repo.update = AsyncMock(
            return_value=make_attendance(id=5, status="present", is_cascade=False)
        )

        payload = _make_payload(attendance_date=_DATE, status="present")
        result = await svc.mark_attendance(SCHOOL_ID, payload, ACTOR_ID)

        assert result.is_cascade is False
        mock_session.commit.assert_awaited_once()

        svc.attendance_repo.update.assert_awaited_once_with(
            5,
            SCHOOL_ID,
            {
                "status": "present",
                "is_cascade": False,
                "cascade_source": None,
                "recorded_by": str(ACTOR_ID),
            },
        )

    @pytest.mark.asyncio
    async def test_mark_attendance_updates_existing_manual(self, mock_session):
        """Existing manual record → status updated; is_cascade stays False."""
        svc = PucAttendanceService(mock_session)
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()
        svc.attendance_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        session_obj = make_session(id=1, session_date=_DATE, is_cancelled=False, offering_id=1)
        svc.session_repo.get_by_id = AsyncMock(return_value=session_obj)
        svc.offering_student_repo.get_by_offering_student = AsyncMock(
            return_value=make_offering_student(is_active=True)
        )

        existing = make_attendance(id=5, status="absent", is_cascade=False)
        svc.attendance_repo.get_by_student_and_session = AsyncMock(return_value=existing)
        svc.attendance_repo.update = AsyncMock(
            return_value=make_attendance(id=5, status="present", is_cascade=False)
        )

        payload = _make_payload(attendance_date=_DATE, status="present")
        await svc.mark_attendance(SCHOOL_ID, payload, ACTOR_ID)

        mock_session.commit.assert_awaited_once()
        svc.attendance_repo.update.assert_awaited_once_with(
            5,
            SCHOOL_ID,
            {
                "status": "present",
                "recorded_by": str(ACTOR_ID),
            },
        )

    @pytest.mark.asyncio
    async def test_mark_attendance_cancelled_session_raises(self, mock_session):
        """Cancelled session raises InvalidDataError; rollback called."""
        svc = PucAttendanceService(mock_session)
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()
        svc.attendance_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        session_obj = make_session(is_cancelled=True, session_date=_DATE)
        svc.session_repo.get_by_id = AsyncMock(return_value=session_obj)

        payload = _make_payload(attendance_date=_DATE)

        with pytest.raises(InvalidDataError, match="cancelled"):
            await svc.mark_attendance(SCHOOL_ID, payload, ACTOR_ID)

        mock_session.rollback.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_mark_attendance_date_mismatch_raises(self, mock_session):
        """attendance_date not matching session_date raises InvalidDataError."""
        svc = PucAttendanceService(mock_session)
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()
        svc.attendance_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        session_obj = make_session(is_cancelled=False, session_date=_DATE)
        svc.session_repo.get_by_id = AsyncMock(return_value=session_obj)

        # Payload date is one day ahead — mismatch.
        payload = _make_payload(attendance_date=_MISMATCH_DATE)

        with pytest.raises(InvalidDataError, match="session_date"):
            await svc.mark_attendance(SCHOOL_ID, payload, ACTOR_ID)

        mock_session.rollback.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_mark_attendance_student_not_in_offering_raises(self, mock_session):
        """Student with no membership in offering raises InvalidDataError."""
        svc = PucAttendanceService(mock_session)
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()
        svc.attendance_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        session_obj = make_session(is_cancelled=False, session_date=_DATE, offering_id=1)
        svc.session_repo.get_by_id = AsyncMock(return_value=session_obj)
        svc.offering_student_repo.get_by_offering_student = AsyncMock(return_value=None)

        payload = _make_payload(attendance_date=_DATE)

        with pytest.raises(InvalidDataError, match="not an active member"):
            await svc.mark_attendance(SCHOOL_ID, payload, ACTOR_ID)

        mock_session.rollback.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_mark_attendance_inactive_membership_raises(self, mock_session):
        """Student with inactive membership raises InvalidDataError."""
        svc = PucAttendanceService(mock_session)
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()
        svc.attendance_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        session_obj = make_session(is_cancelled=False, session_date=_DATE, offering_id=1)
        svc.session_repo.get_by_id = AsyncMock(return_value=session_obj)
        svc.offering_student_repo.get_by_offering_student = AsyncMock(
            return_value=make_offering_student(is_active=False)
        )

        payload = _make_payload(attendance_date=_DATE)

        with pytest.raises(InvalidDataError, match="not an active member"):
            await svc.mark_attendance(SCHOOL_ID, payload, ACTOR_ID)

        mock_session.rollback.assert_awaited_once()

    # ------------------------------------------------------------------
    # bulk_mark_attendance
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_bulk_mark_attendance_inserts_new_records(self, mock_session):
        """Two new records → bulk_insert_attendance called; created_count==2."""
        svc = PucAttendanceService(mock_session)
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()
        svc.attendance_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        session_obj = make_session(id=1, session_date=_DATE, is_cancelled=False, offering_id=1)
        svc.session_repo.get_by_id = AsyncMock(return_value=session_obj)
        svc.offering_repo.get_students_in_offering = AsyncMock(
            return_value=[_Attr(student_id=1), _Attr(student_id=2)]
        )
        svc.attendance_repo.get_attendance_for_session = AsyncMock(return_value=[])
        svc.attendance_repo.bulk_insert_attendance = AsyncMock(return_value=None)

        records = [
            _make_payload(student_id=1, attendance_date=_DATE, status="present"),
            _make_payload(student_id=2, attendance_date=_DATE, status="present"),
        ]
        bulk_payload = _make_bulk_payload(records)

        result = await svc.bulk_mark_attendance(SCHOOL_ID, bulk_payload, ACTOR_ID)

        assert result.created_count == 2
        assert result.updated_count == 0
        svc.attendance_repo.bulk_insert_attendance.assert_awaited_once()
        # Verify exactly 2 dicts were passed.
        call_args = svc.attendance_repo.bulk_insert_attendance.call_args[0][0]
        assert len(call_args) == 2
        mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_bulk_mark_attendance_updates_existing_records(self, mock_session):
        """One student already has a manual attendance row → update called."""
        svc = PucAttendanceService(mock_session)
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()
        svc.attendance_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        session_obj = make_session(id=1, session_date=_DATE, is_cancelled=False, offering_id=1)
        svc.session_repo.get_by_id = AsyncMock(return_value=session_obj)
        svc.offering_repo.get_students_in_offering = AsyncMock(
            return_value=[_Attr(student_id=STUDENT_ID)]
        )
        existing_row = make_attendance(
            id=10, student_id=STUDENT_ID, is_cascade=False, status="absent"
        )
        svc.attendance_repo.get_attendance_for_session = AsyncMock(
            return_value=[existing_row]
        )
        svc.attendance_repo.update = AsyncMock(return_value=existing_row)
        svc.attendance_repo.bulk_insert_attendance = AsyncMock(return_value=None)

        records = [_make_payload(student_id=STUDENT_ID, attendance_date=_DATE, status="present")]
        bulk_payload = _make_bulk_payload(records)

        result = await svc.bulk_mark_attendance(SCHOOL_ID, bulk_payload, ACTOR_ID)

        assert result.updated_count == 1
        assert result.created_count == 0
        svc.attendance_repo.update.assert_awaited_once()
        # bulk_insert should NOT have been called (no_new rows).
        svc.attendance_repo.bulk_insert_attendance.assert_not_awaited()
        mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_bulk_mark_attendance_skips_non_roster_students(self, mock_session):
        """Student not in offering roster is rejected; valid student is processed."""
        svc = PucAttendanceService(mock_session)
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()
        svc.attendance_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        session_obj = make_session(id=1, session_date=_DATE, is_cancelled=False, offering_id=1)
        svc.session_repo.get_by_id = AsyncMock(return_value=session_obj)
        # Only student_id=1 is in the roster.
        svc.offering_repo.get_students_in_offering = AsyncMock(
            return_value=[_Attr(student_id=1)]
        )
        svc.attendance_repo.get_attendance_for_session = AsyncMock(return_value=[])
        svc.attendance_repo.bulk_insert_attendance = AsyncMock(return_value=None)

        records = [
            _make_payload(student_id=1, attendance_date=_DATE, status="present"),
            _make_payload(student_id=99, attendance_date=_DATE, status="present"),
        ]
        bulk_payload = _make_bulk_payload(records)

        result = await svc.bulk_mark_attendance(SCHOOL_ID, bulk_payload, ACTOR_ID)

        assert result.created_count == 1
        assert len(result.errors) == 1
        assert result.errors[0]["student_id"] == 99

    @pytest.mark.asyncio
    async def test_bulk_mark_attendance_cancelled_session_raises(self, mock_session):
        """Cancelled session raises InvalidDataError; rollback called."""
        svc = PucAttendanceService(mock_session)
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()
        svc.attendance_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        session_obj = make_session(id=1, session_date=_DATE, is_cancelled=True)
        svc.session_repo.get_by_id = AsyncMock(return_value=session_obj)

        records = [_make_payload(attendance_date=_DATE)]
        bulk_payload = _make_bulk_payload(records)

        with pytest.raises(InvalidDataError):
            await svc.bulk_mark_attendance(SCHOOL_ID, bulk_payload, ACTOR_ID)

        mock_session.rollback.assert_awaited_once()

    # ------------------------------------------------------------------
    # get_attendance_by_session
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_attendance_by_session_returns_list(self, mock_session):
        """Valid session with one attendance record → list of length 1."""
        svc = PucAttendanceService(mock_session)
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()
        svc.attendance_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        session_obj = make_session(id=1, session_date=_DATE, is_cancelled=False)
        svc.session_repo.get_by_id = AsyncMock(return_value=session_obj)
        svc.attendance_repo.get_attendance_for_session = AsyncMock(
            return_value=[make_attendance(attendance_date=_DATE)]
        )

        result = await svc.get_attendance_by_session(SCHOOL_ID, 1)

        assert len(result) == 1
        assert isinstance(result[0], SubjectAttendanceResponse)

    # ------------------------------------------------------------------
    # get_student_summary
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_student_summary_returns_correct_counts(self, mock_session):
        """get_full_attendance_summary dict is mapped correctly to AttendanceSummary."""
        svc = PucAttendanceService(mock_session)
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()
        svc.attendance_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        svc.attendance_repo.get_full_attendance_summary = AsyncMock(
            return_value={
                "total_sessions": 20,
                "present_count": 18,
                "absent_count": 2,
                "late_count": 0,
                "excused_count": 0,
            }
        )

        result = await svc.get_student_summary(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            subject_id=101,
            academic_year_id=ACADEMIC_YEAR_ID,
        )

        assert result.total_sessions == 20
        assert result.present_count == 18
        assert result.absent_count == 2
        assert result.late_count == 0
        assert result.excused_count == 0


# ===========================================================================
# TestPucCascadeAttendanceService
# ===========================================================================


class TestPucCascadeAttendanceService:

    # ------------------------------------------------------------------
    # cascade_daily_to_subject
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_cascade_inserts_new_records(self, mock_session):
        """One active membership, one session, no existing records → create called."""
        svc = PucCascadeAttendanceService(mock_session)
        svc.attendance_repo = AsyncMock()
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        membership = make_offering_student(offering_id=1, subject_id=101)
        svc.offering_student_repo.get_active_for_student_year = AsyncMock(
            return_value=[membership]
        )
        svc.session_repo.get_sessions_for_date = AsyncMock(
            return_value=[make_session(id=1, offering_id=1, session_type="theory")]
        )
        svc.attendance_repo.get_cascade_records_for_student_date = AsyncMock(return_value=[])
        svc.attendance_repo.get_manual_session_ids_for_student_date = AsyncMock(return_value=set())
        svc.attendance_repo.create = AsyncMock(
            return_value=make_attendance(id=1, is_cascade=True, status="present")
        )

        result = await svc.cascade_daily_to_subject(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            attendance_date=_DATE,
            daily_status="present",
            cascade_source="daily_attendance",
            academic_year_id=ACADEMIC_YEAR_ID,
        )

        assert result.cascaded_count == 1
        assert result.skipped_count == 0
        svc.attendance_repo.create.assert_awaited_once()
        mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_cascade_skips_manual_records(self, mock_session):
        """Session has a manual record → skipped; no create or update called."""
        svc = PucCascadeAttendanceService(mock_session)
        svc.attendance_repo = AsyncMock()
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        membership = make_offering_student(offering_id=1, subject_id=101)
        svc.offering_student_repo.get_active_for_student_year = AsyncMock(
            return_value=[membership]
        )
        svc.session_repo.get_sessions_for_date = AsyncMock(
            return_value=[make_session(id=1, offering_id=1)]
        )
        svc.attendance_repo.get_cascade_records_for_student_date = AsyncMock(return_value=[])
        # session_id=1 is a manual record.
        svc.attendance_repo.get_manual_session_ids_for_student_date = AsyncMock(return_value={1})
        svc.attendance_repo.create = AsyncMock()

        result = await svc.cascade_daily_to_subject(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            attendance_date=_DATE,
            daily_status="absent",
            cascade_source="daily_attendance",
            academic_year_id=ACADEMIC_YEAR_ID,
        )

        assert result.skipped_count == 1
        assert result.cascaded_count == 0
        svc.attendance_repo.create.assert_not_awaited()
        mock_session.commit.assert_awaited_once()

    @pytest.mark.asyncio
    async def test_cascade_updates_existing_cascade_record_if_status_changed(self, mock_session):
        """Existing cascade record with different status → update called."""
        svc = PucCascadeAttendanceService(mock_session)
        svc.attendance_repo = AsyncMock()
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        membership = make_offering_student(offering_id=1, subject_id=101)
        svc.offering_student_repo.get_active_for_student_year = AsyncMock(
            return_value=[membership]
        )
        svc.session_repo.get_sessions_for_date = AsyncMock(
            return_value=[make_session(id=1, offering_id=1)]
        )

        # Existing cascade record has status "present" but daily_status is "absent".
        existing_cascade = make_attendance(
            id=5, session_id=1, status="present", is_cascade=True
        )
        svc.attendance_repo.get_cascade_records_for_student_date = AsyncMock(
            return_value=[existing_cascade]
        )
        svc.attendance_repo.get_manual_session_ids_for_student_date = AsyncMock(return_value=set())
        svc.attendance_repo.update = AsyncMock(
            return_value=make_attendance(id=5, status="absent", is_cascade=True)
        )

        result = await svc.cascade_daily_to_subject(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            attendance_date=_DATE,
            daily_status="absent",
            cascade_source="daily_attendance",
            academic_year_id=ACADEMIC_YEAR_ID,
        )

        assert result.cascaded_count == 1
        svc.attendance_repo.update.assert_awaited_once_with(
            5,
            SCHOOL_ID,
            {"status": "absent"},
        )

    @pytest.mark.asyncio
    async def test_cascade_no_memberships_returns_empty(self, mock_session):
        """No active memberships → early return; no sessions queried, no commit."""
        svc = PucCascadeAttendanceService(mock_session)
        svc.attendance_repo = AsyncMock()
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        svc.offering_student_repo.get_active_for_student_year = AsyncMock(return_value=[])

        result = await svc.cascade_daily_to_subject(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            attendance_date=_DATE,
            daily_status="present",
            cascade_source="daily_attendance",
            academic_year_id=ACADEMIC_YEAR_ID,
        )

        assert result.cascaded_count == 0
        svc.session_repo.get_sessions_for_date.assert_not_awaited()
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_cascade_no_sessions_returns_empty(self, mock_session):
        """Active memberships exist but no sessions on date → early return, no commit."""
        svc = PucCascadeAttendanceService(mock_session)
        svc.attendance_repo = AsyncMock()
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        membership = make_offering_student(offering_id=1, subject_id=101)
        svc.offering_student_repo.get_active_for_student_year = AsyncMock(
            return_value=[membership]
        )
        svc.session_repo.get_sessions_for_date = AsyncMock(return_value=[])

        result = await svc.cascade_daily_to_subject(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            attendance_date=_DATE,
            daily_status="present",
            cascade_source="daily_attendance",
            academic_year_id=ACADEMIC_YEAR_ID,
        )

        assert result.cascaded_count == 0
        mock_session.commit.assert_not_awaited()
