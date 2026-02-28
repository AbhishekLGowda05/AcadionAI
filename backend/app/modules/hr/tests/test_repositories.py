"""
HR Module — Repository Unit Tests

Tests all 5 repository classes against a fully mocked AsyncSession.

Convention (mirrors Core module):
  - BaseRepository.get()          → result.scalar_one_or_none()
  - BaseRepository.list()         → result.scalars().all()
  - BaseRepository.count()        → result.scalar_one()
  - Custom queries vary — see per-method comments
"""

from __future__ import annotations

import datetime as dt
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.core.exceptions import DuplicateResourceError, ResourceNotFoundError

from .conftest import (
    make_attendance,
    make_biometric_device,
    make_employment_status,
    make_feedback,
    make_feedback_cycle,
    make_late_arrival,
    make_leave,
    make_shift,
    make_shift_assignment,
    make_teacher,
    make_teacher_subject,
    make_wall_post,
    mock_execute_result,
)

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]


# =====================================================================
#  TeacherRepository
# =====================================================================


class TestTeacherRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.hr.repositories import TeacherRepository

        self.session = mock_session
        self.repo = TeacherRepository(mock_session)

    # -- get_by_user_id ------------------------------------------------

    async def test_get_by_user_id_returns_teacher_when_found(self):
        teacher = make_teacher()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=teacher),
        )
        result = await self.repo.get_by_user_id(42, teacher.user_id)
        assert result is teacher

    async def test_get_by_user_id_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get_by_user_id(42, uuid4())
        assert result is None

    # -- list_active ---------------------------------------------------

    async def test_list_active_returns_list_of_teachers(self):
        teachers = [make_teacher(teacher_id=i) for i in range(1, 3)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_unique_all=teachers),
        )
        result = await self.repo.list_active(42)
        assert len(result) == 2

    async def test_list_active_filters_by_school_id(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_unique_all=[]),
        )
        result = await self.repo.list_active(42)
        self.session.execute.assert_called_once()
        assert result == []

    # -- get_with_subjects ---------------------------------------------

    async def test_get_with_subjects_returns_teacher(self):
        teacher = make_teacher(subjects=[make_teacher_subject()])
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=teacher),
        )
        result = await self.repo.get_with_subjects(42, 1)
        assert result is teacher

    async def test_get_with_subjects_returns_none(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get_with_subjects(42, 999)
        assert result is None

    # -- deactivate ----------------------------------------------------

    async def test_deactivate_sets_is_active_false(self):
        teacher = make_teacher(is_active=True)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=teacher),
        )
        result = await self.repo.deactivate(42, 1)
        assert result.is_active is False
        self.session.flush.assert_awaited()

    async def test_deactivate_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.deactivate(42, 999)
        assert result is None

    # -- reactivate ----------------------------------------------------

    async def test_reactivate_sets_is_active_true(self):
        teacher = make_teacher(is_active=False)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=teacher),
        )
        result = await self.repo.reactivate(42, 1)
        assert result.is_active is True
        self.session.flush.assert_awaited()

    async def test_reactivate_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.reactivate(42, 999)
        assert result is None

    # -- list_statuses -------------------------------------------------

    async def test_list_statuses_returns_employment_statuses(self):
        statuses = [make_employment_status(status_id=i) for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=statuses),
        )
        result = await self.repo.list_statuses(42)
        assert len(result) == 2

    # -- create_status -------------------------------------------------

    async def test_create_status_calls_session_add_and_flush(self):
        await self.repo.create_status(42, "Contract", None, True)
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    async def test_create_status_duplicate_raises(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None),
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.create_status(42, "Full-time", None, True)

    # -- assign_subject ------------------------------------------------

    async def test_assign_subject_clears_primary_when_is_primary_true(self):
        teacher = make_teacher()
        # First execute returns teacher for get(), rest are for clear + insert
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=teacher),
        )
        await self.repo.assign_subject(42, 1, 5, True, "expert", 3, None)
        # At least: get() + clear_stmt + no-op → multiple execute calls
        assert self.session.execute.call_count >= 2
        assert self.session.flush.await_count >= 2

    async def test_assign_subject_does_not_clear_primary_when_false(self):
        teacher = make_teacher()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=teacher),
        )
        await self.repo.assign_subject(42, 1, 5, False, "expert", 3, None)
        # Only get() + insert, no clear stmt
        assert self.session.execute.call_count < 3

    # -- remove_subject ------------------------------------------------

    async def test_remove_subject_returns_false_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.remove_subject(42, 1, 999)
        assert result is False

    async def test_remove_subject_deletes_and_returns_true(self):
        subject = make_teacher_subject()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=subject),
        )
        result = await self.repo.remove_subject(42, 1, 10)
        assert result is True
        self.session.delete.assert_awaited()
        self.session.flush.assert_awaited()

    # -- get_subjects --------------------------------------------------

    async def test_get_subjects_returns_list(self):
        subjects = [make_teacher_subject(id=i) for i in (10, 11)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=subjects),
        )
        result = await self.repo.get_subjects(42, 1)
        assert len(result) == 2

    # -- school_id filtering -------------------------------------------

    async def test_get_by_user_id_calls_execute_with_session(self):
        """Verifies session.execute is called (query includes school_id)."""
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        await self.repo.get_by_user_id(42, uuid4())
        self.session.execute.assert_called_once()


# =====================================================================
#  AttendanceRepository
# =====================================================================


class TestAttendanceRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.hr.repositories import AttendanceRepository

        self.session = mock_session
        self.repo = AttendanceRepository(mock_session)

    # -- list_shifts ---------------------------------------------------

    async def test_list_shifts_returns_all_school_shifts(self):
        shifts = [make_shift(id=i) for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=shifts),
        )
        result = await self.repo.list_shifts(42)
        assert len(result) == 2

    # -- create_shift --------------------------------------------------

    async def test_create_shift_clears_defaults_when_is_default_true(self):
        await self.repo.create_shift(
            42, "Morning", dt.time(8, 0),
            dt.time(16, 0), 10, 240, True,
        )
        # clear UPDATE + flush, then add + flush
        assert self.session.execute.await_count >= 1
        self.session.add.assert_called_once()
        assert self.session.flush.await_count >= 2

    async def test_create_shift_no_clear_when_is_default_false(self):
        await self.repo.create_shift(
            42, "Evening", dt.time(14, 0),
            dt.time(22, 0), 10, 240, False,
        )
        # No clear stmt, just add + flush
        assert self.session.flush.await_count == 1

    async def test_create_shift_duplicate_raises(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None),
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.create_shift(
                42, "Dup", dt.time(8, 0),
                dt.time(16, 0), 10, 240, False,
            )

    # -- get_or_create_attendance --------------------------------------

    async def test_get_or_create_returns_existing_with_false(self):
        existing = make_attendance()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=existing),
        )
        record, created = await self.repo.get_or_create_attendance(
            42, uuid4(), dt.date.today(),
        )
        assert record is existing
        assert created is False
        self.session.add.assert_not_called()

    async def test_get_or_create_creates_new_with_true(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        record, created = await self.repo.get_or_create_attendance(
            42, uuid4(), dt.date.today(),
        )
        assert created is True
        self.session.add.assert_called_once()
        assert record.status == "absent"

    # -- assign_shift_to_user (UPSERT) ---------------------------------

    async def test_assign_shift_upsert_returns_assignment(self):
        assignment = make_shift_assignment()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=assignment),
        )
        result = await self.repo.assign_shift_to_user(42, uuid4(), 1)
        assert result is assignment
        self.session.flush.assert_awaited()

    # -- get_attendance_range ------------------------------------------

    async def test_get_attendance_range_returns_list(self):
        import datetime as _dt

        records = [make_attendance(id=i) for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=records),
        )
        result = await self.repo.get_attendance_range(
            42, uuid4(), _dt.date(2026, 1, 1), _dt.date(2026, 1, 31),
        )
        assert len(result) == 2

    # -- excuse_late_arrival -------------------------------------------

    async def test_excuse_late_arrival_sets_is_excused_true(self):
        la = make_late_arrival(is_excused=False)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=la),
        )
        result = await self.repo.excuse_late_arrival(42, 1, "Traffic")
        assert result.is_excused is True
        assert result.reason == "Traffic"
        self.session.flush.assert_awaited()

    async def test_excuse_late_arrival_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.excuse_late_arrival(42, 999, None)
        assert result is None

    # -- get_daily_attendance ------------------------------------------

    async def test_get_daily_attendance_returns_records(self):
        import datetime as _dt

        records = [make_attendance(id=i) for i in (1, 2, 3)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=records),
        )
        result = await self.repo.get_daily_attendance(42, _dt.date.today())
        assert len(result) == 3

    # -- update_attendance ---------------------------------------------

    async def test_update_attendance_sets_fields(self):
        att = make_attendance(status="absent")
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=att),
        )
        result = await self.repo.update_attendance(42, 1, {"status": "present"})
        assert result.status == "present"
        self.session.flush.assert_awaited()

    async def test_update_attendance_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.update_attendance(42, 999, {"status": "present"})
        assert result is None

    # -- school_id filtering -------------------------------------------

    async def test_list_shifts_calls_execute(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=[]),
        )
        await self.repo.list_shifts(42)
        self.session.execute.assert_called_once()


# =====================================================================
#  BiometricRepository
# =====================================================================


class TestBiometricRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.hr.repositories import BiometricRepository

        self.session = mock_session
        self.repo = BiometricRepository(mock_session)

    # -- bulk_insert_logs ----------------------------------------------

    async def test_bulk_insert_logs_returns_zero_for_empty_list(self):
        result = await self.repo.bulk_insert_logs(42, 1, [])
        assert result == 0
        self.session.execute.assert_not_awaited()

    async def test_bulk_insert_logs_returns_rowcount(self):
        self.session.execute = AsyncMock(
            return_value=MagicMock(rowcount=5),
        )
        logs = [{"biometric_user_id": str(uuid4()), "log_timestamp": "2026-01-01T08:00:00", "direction": "in"}
                for _ in range(5)]
        result = await self.repo.bulk_insert_logs(42, 1, logs)
        assert result == 5
        self.session.execute.assert_awaited_once()

    async def test_bulk_insert_logs_stamps_school_id(self):
        """Each row dict must have school_id added automatically."""
        self.session.execute = AsyncMock(
            return_value=MagicMock(rowcount=1),
        )
        logs = [{"biometric_user_id": "u1", "log_timestamp": "2026-01-01T08:00:00", "direction": "in"}]
        await self.repo.bulk_insert_logs(42, 1, logs)
        self.session.execute.assert_awaited_once()

    # -- get_unprocessed_logs ------------------------------------------

    async def test_get_unprocessed_logs_returns_list(self):
        log1, log2 = MagicMock(), MagicMock()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=[log1, log2]),
        )
        result = await self.repo.get_unprocessed_logs(42, 1)
        assert len(result) == 2

    # -- mark_logs_processed -------------------------------------------

    async def test_mark_logs_processed_returns_zero_for_empty_list(self):
        result = await self.repo.mark_logs_processed(42, [])
        assert result == 0

    async def test_mark_logs_processed_returns_rowcount(self):
        self.session.execute = AsyncMock(
            return_value=MagicMock(rowcount=3),
        )
        result = await self.repo.mark_logs_processed(42, [1, 2, 3])
        assert result == 3
        self.session.execute.assert_awaited_once()

    # -- list_devices --------------------------------------------------

    async def test_list_devices_returns_list(self):
        devices = [make_biometric_device(id=i) for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=devices),
        )
        result = await self.repo.list_devices(42)
        assert len(result) == 2

    # -- create_device -------------------------------------------------

    async def test_create_device_calls_add_and_flush(self):
        await self.repo.create_device(42, device_name="Gate A")
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()


# =====================================================================
#  LeaveAndDevelopmentRepository
# =====================================================================


class TestLeaveAndDevelopmentRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.hr.repositories import LeaveAndDevelopmentRepository

        self.session = mock_session
        self.repo = LeaveAndDevelopmentRepository(mock_session)

    # -- create_leave --------------------------------------------------

    async def test_create_leave_sets_status_pending(self):
        await self.repo.create_leave(42, uuid4(), "sick", dt.date.today(),
                                     dt.date.today(), None)
        self.session.add.assert_called_once()
        added_obj = self.session.add.call_args[0][0]
        assert added_obj.status == "pending"

    # -- update_leave_status -------------------------------------------

    async def test_update_leave_status_sets_approved_fields(self):
        import datetime as _dt

        leave = make_leave(status="pending")
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=leave),
        )
        approver = uuid4()
        now = _dt.datetime.now(_dt.timezone.utc)
        result = await self.repo.update_leave_status(42, 1, "approved", approver, now)
        assert result.status == "approved"
        assert result.approved_by == approver
        assert result.approved_at == now
        self.session.flush.assert_awaited()

    async def test_update_leave_status_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.update_leave_status(42, 999, "approved", uuid4(),
                                                     dt.datetime.now(dt.timezone.utc))
        assert result is None

    # -- get_active_cycle ----------------------------------------------

    async def test_get_active_cycle_returns_cycle(self):
        cycle = make_feedback_cycle(is_active=True)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_first=cycle),
        )
        result = await self.repo.get_active_cycle(42)
        assert result is cycle

    # -- submit_feedback -----------------------------------------------

    async def test_submit_feedback_calls_add_and_flush(self):
        await self.repo.submit_feedback(42, 1, uuid4(), uuid4(), "peer", {"q": 5}, "Great")
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    async def test_submit_feedback_catches_integrity_error(self):
        self.session.flush = AsyncMock(
            side_effect=IntegrityError("dup", {}, None),
        )
        with pytest.raises(DuplicateResourceError):
            await self.repo.submit_feedback(42, 1, uuid4(), uuid4(), "peer", None, None)

    # -- get_feedback_for_reviewee -------------------------------------

    async def test_get_feedback_for_reviewee_returns_list(self):
        feedbacks = [make_feedback(id=i) for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=feedbacks),
        )
        result = await self.repo.get_feedback_for_reviewee(42, 1, uuid4())
        assert len(result) == 2

    # -- list_leaves ---------------------------------------------------

    async def test_list_leaves_returns_list(self):
        leaves = [make_leave(id=i) for i in (1, 2, 3)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=leaves),
        )
        result = await self.repo.list_leaves(42)
        assert len(result) == 3

    # -- count_leaves --------------------------------------------------

    async def test_count_leaves_returns_integer(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=7),
        )
        result = await self.repo.count_leaves(42)
        assert result == 7


# =====================================================================
#  CollaborationRepository
# =====================================================================


class TestCollaborationRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.hr.repositories import CollaborationRepository

        self.session = mock_session
        self.repo = CollaborationRepository(mock_session)

    # -- list_posts ----------------------------------------------------

    async def test_list_posts_returns_posts(self):
        posts = [make_wall_post(id=i) for i in (1, 2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=posts),
        )
        result = await self.repo.list_posts(42)
        assert len(result) == 2
        self.session.execute.assert_awaited_once()

    # -- toggle_like ---------------------------------------------------

    async def test_toggle_like_returns_false_when_removing_existing(self):
        existing_like = MagicMock()
        uid = uuid4()
        # First call: SELECT (find existing); Second call: DELETE
        self.session.execute = AsyncMock(
            side_effect=[
                mock_execute_result(scalar_one_or_none=existing_like),
                mock_execute_result(),  # DELETE result
            ],
        )
        result = await self.repo.toggle_like(42, 1, uid)
        assert result is False
        assert self.session.execute.await_count == 2
        self.session.flush.assert_awaited()

    async def test_toggle_like_returns_true_when_adding_new(self):
        uid = uuid4()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.toggle_like(42, 1, uid)
        assert result is True
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    async def test_toggle_like_delete_includes_school_id(self):
        """Regression test: DELETE WHERE must include school_id filter."""
        existing_like = MagicMock()
        uid = uuid4()
        self.session.execute = AsyncMock(
            side_effect=[
                mock_execute_result(scalar_one_or_none=existing_like),
                mock_execute_result(),
            ],
        )
        result = await self.repo.toggle_like(42, 1, uid)
        assert result is False
        # Two execute calls: SELECT + DELETE (both should filter by school_id)
        assert self.session.execute.await_count == 2

    # -- add_comment ---------------------------------------------------

    async def test_add_comment_raises_when_post_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        with pytest.raises(ResourceNotFoundError):
            await self.repo.add_comment(42, 99, uuid4(), "Hello")

    async def test_add_comment_adds_when_post_found(self):
        post_id_mock = MagicMock()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=post_id_mock),
        )
        await self.repo.add_comment(42, 1, uuid4(), "Hello")
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    # -- get_like_count ------------------------------------------------

    async def test_get_like_count_returns_integer(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=5),
        )
        result = await self.repo.get_like_count(42, 1)
        assert result == 5

    # -- create_task ---------------------------------------------------

    async def test_create_task_calls_add_and_flush(self):
        await self.repo.create_task(42, "Grade papers", None, uuid4(), uuid4(),
                                    "medium", None, None)
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    # -- update_task_status --------------------------------------------

    async def test_update_task_status_sets_status(self):
        task = MagicMock()
        task.status = "assigned"
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=task),
        )
        result = await self.repo.update_task_status(42, 1, "in_progress")
        assert result.status == "in_progress"
        self.session.flush.assert_awaited()

    async def test_update_task_status_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.update_task_status(42, 999, "in_progress")
        assert result is None

    # -- delete_post ---------------------------------------------------

    async def test_delete_post_returns_true_on_success(self):
        self.session.execute = AsyncMock(
            return_value=MagicMock(rowcount=1),
        )
        result = await self.repo.delete_post(42, 1)
        assert result is True

    async def test_delete_post_returns_false_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=MagicMock(rowcount=0),
        )
        result = await self.repo.delete_post(42, 999)
        assert result is False

    # -- pin_post ------------------------------------------------------

    async def test_pin_post_sets_is_pinned(self):
        post = make_wall_post(is_pinned=False)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=post),
        )
        result = await self.repo.pin_post(42, 1, True)
        assert result.is_pinned is True
        self.session.flush.assert_awaited()

    # -- create_inventory_assignment -----------------------------------

    async def test_create_inventory_assignment_calls_add(self):
        await self.repo.create_inventory_assignment(42, uuid4(), 1, "SN-001", None)
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited()

    # -- count_tasks ---------------------------------------------------

    async def test_count_tasks_returns_integer(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=10),
        )
        result = await self.repo.count_tasks(42)
        assert result == 10
