"""
HR Module — Service Unit Tests

Every service is tested with MOCKED REPOSITORIES (AsyncMock), not real DB.
Covers business rules, permission guards, state machines, multi-tenant isolation,
and commit contracts.
"""

from __future__ import annotations

import datetime as dt
import inspect
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import UUID, uuid4

import pytest

from app.core.exceptions import (
    DuplicateResourceError,
    InsufficientPermissionsError,
    InvalidDataError,
    ResourceNotFoundError,
)

from .conftest import (
    make_attendance,
    make_biometric_device,
    make_development_activity,
    make_employment_status,
    make_feedback,
    make_feedback_cycle,
    make_inventory_assignment,
    make_late_arrival,
    make_leave,
    make_shift,
    make_shift_assignment,
    make_task,
    make_teacher,
    make_teacher_subject,
    make_user,
    make_wall_post,
)

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]


# =====================================================================
#  TeacherService
# =====================================================================


class TestTeacherService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.hr.services.teacher_service import TeacherService

        self.session = mock_session
        self.svc = TeacherService(mock_session)
        self.svc.repo = AsyncMock()

    # -- list_teachers -------------------------------------------------

    async def test_list_teachers_returns_paginated_response(self, admin_user):
        self.svc.repo.count = AsyncMock(return_value=3)
        teachers = [make_teacher(teacher_id=i) for i in range(1, 4)]
        self.svc.repo.list_active = AsyncMock(return_value=teachers)
        
        # Mock both TeacherSummary.model_validate and TeacherListResponse constructor
        mock_summary = MagicMock()
        mock_response = MagicMock()
        mock_response.total = 3
        mock_response.items = [mock_summary, mock_summary, mock_summary]
        
        with patch(
            "app.modules.hr.services.teacher_service.TeacherSummary.model_validate",
            return_value=mock_summary,
        ), patch(
            "app.modules.hr.services.teacher_service.TeacherListResponse",
            return_value=mock_response,
        ):
            result = await self.svc.list_teachers(admin_user)
        
        assert result.total == 3
        assert len(result.items) == 3

    # -- get_teacher ---------------------------------------------------

    async def test_get_teacher_returns_response_when_found(self, admin_user):
        teacher = make_teacher()
        self.svc.repo.get_with_subjects = AsyncMock(return_value=teacher)
        with patch(
            "app.modules.hr.services.teacher_service.TeacherResponse.model_validate",
            return_value=MagicMock(teacher_id=1),
        ) as mv:
            result = await self.svc.get_teacher(1, admin_user)
            mv.assert_called_once_with(teacher)
        assert result.teacher_id == 1

    async def test_get_teacher_raises_not_found_when_none(self, admin_user):
        self.svc.repo.get_with_subjects = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.get_teacher(999, admin_user)

    # -- create_teacher ------------------------------------------------

    async def test_create_teacher_raises_duplicate_when_user_id_exists(self, admin_user):
        self.svc.repo.exists_by = AsyncMock(return_value=True)
        data = MagicMock()
        data.user_id = uuid4()
        with pytest.raises(DuplicateResourceError):
            await self.svc.create_teacher(data, admin_user)

    async def test_create_teacher_calls_commit_on_success(self, admin_user):
        self.svc.repo.exists_by = AsyncMock(return_value=False)
        teacher = make_teacher()
        self.svc.repo.create = AsyncMock(return_value=teacher)
        self.svc.repo.get_with_subjects = AsyncMock(return_value=teacher)
        data = MagicMock()
        data.model_dump.return_value = {"user_id": uuid4()}
        with patch(
            "app.modules.hr.services.teacher_service.TeacherResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.create_teacher(data, admin_user)
        self.session.commit.assert_awaited()

    async def test_create_teacher_school_id_from_current_user(self, admin_user):
        self.svc.repo.exists_by = AsyncMock(return_value=False)
        teacher = make_teacher()
        self.svc.repo.create = AsyncMock(return_value=teacher)
        self.svc.repo.get_with_subjects = AsyncMock(return_value=teacher)
        data = MagicMock()
        data.model_dump.return_value = {"user_id": uuid4()}
        with patch(
            "app.modules.hr.services.teacher_service.TeacherResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.create_teacher(data, admin_user)
        call_kwargs = self.svc.repo.create.call_args
        data_dict = call_kwargs[0][0]
        assert data_dict["school_id"] == 42

    # -- deactivate_teacher --------------------------------------------

    async def test_deactivate_teacher_raises_permission_denied_for_non_admin(
        self, staff_user,
    ):
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.deactivate_teacher(1, staff_user)
        self.svc.repo.deactivate.assert_not_awaited()

    async def test_deactivate_teacher_raises_invalid_data_when_already_inactive(
        self, admin_user,
    ):
        teacher = make_teacher(is_active=False)
        self.svc.repo.get = AsyncMock(return_value=teacher)
        with pytest.raises(InvalidDataError):
            await self.svc.deactivate_teacher(1, admin_user)

    async def test_deactivate_teacher_success(self, admin_user):
        teacher = make_teacher(is_active=True)
        self.svc.repo.get = AsyncMock(return_value=teacher)
        self.svc.repo.deactivate = AsyncMock(return_value=teacher)
        with patch(
            "app.modules.hr.services.teacher_service.TeacherResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.deactivate_teacher(1, admin_user)
        self.session.commit.assert_awaited()

    async def test_deactivate_teacher_raises_not_found(self, admin_user):
        self.svc.repo.get = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.deactivate_teacher(999, admin_user)

    # -- reactivate_teacher --------------------------------------------

    async def test_reactivate_teacher_raises_invalid_data_when_already_active(
        self, admin_user,
    ):
        teacher = make_teacher(is_active=True)
        self.svc.repo.get = AsyncMock(return_value=teacher)
        with pytest.raises(InvalidDataError):
            await self.svc.reactivate_teacher(1, admin_user)

    async def test_reactivate_teacher_success(self, admin_user):
        teacher = make_teacher(is_active=False)
        self.svc.repo.get = AsyncMock(return_value=teacher)
        self.svc.repo.reactivate = AsyncMock(return_value=teacher)
        with patch(
            "app.modules.hr.services.teacher_service.TeacherResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.reactivate_teacher(1, admin_user)
        self.session.commit.assert_awaited()

    # -- delete_teacher ------------------------------------------------

    async def test_delete_teacher_raises_permission_denied_for_non_admin(self, staff_user):
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.delete_teacher(1, staff_user)

    async def test_delete_teacher_success(self, admin_user):
        teacher = make_teacher()
        self.svc.repo.get = AsyncMock(return_value=teacher)
        self.svc.repo.delete = AsyncMock()
        await self.svc.delete_teacher(1, admin_user)
        self.session.commit.assert_awaited()

    # -- assign_subject ------------------------------------------------

    async def test_assign_subject_raises_when_teacher_not_found(self, admin_user):
        self.svc.repo.get = AsyncMock(return_value=None)
        data = MagicMock(subject_id=5)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.assign_subject(1, data, admin_user)

    async def test_assign_subject_raises_duplicate(self, admin_user):
        teacher = make_teacher()
        self.svc.repo.get = AsyncMock(return_value=teacher)
        existing = make_teacher_subject(subject_id=5)
        self.svc.repo.get_subjects = AsyncMock(return_value=[existing])
        data = MagicMock(subject_id=5)
        with pytest.raises(DuplicateResourceError):
            await self.svc.assign_subject(1, data, admin_user)

    async def test_assign_subject_success(self, admin_user):
        teacher = make_teacher()
        self.svc.repo.get = AsyncMock(return_value=teacher)
        self.svc.repo.get_subjects = AsyncMock(return_value=[])
        new_sub = make_teacher_subject()
        self.svc.repo.assign_subject = AsyncMock(return_value=new_sub)
        data = MagicMock(
            subject_id=5, is_primary=False, proficiency_level="expert",
            years_teaching_subject=3, certification_number=None,
        )
        with patch(
            "app.modules.hr.services.teacher_service.TeacherSubjectResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.assign_subject(1, data, admin_user)
        self.session.commit.assert_awaited()

    # -- remove_subject_assignment -------------------------------------

    async def test_remove_subject_raises_when_last_primary(self, admin_user):
        primary = make_teacher_subject(id=10, is_primary=True)
        self.svc.repo.get_subjects = AsyncMock(return_value=[primary])
        with pytest.raises(InvalidDataError):
            await self.svc.remove_subject_assignment(1, 10, admin_user)

    async def test_remove_subject_succeeds_when_not_last(self, admin_user):
        s1 = make_teacher_subject(id=10, is_primary=True)
        s2 = make_teacher_subject(id=11, is_primary=False)
        self.svc.repo.get_subjects = AsyncMock(return_value=[s1, s2])
        self.svc.repo.remove_subject = AsyncMock(return_value=True)
        await self.svc.remove_subject_assignment(1, 11, admin_user)
        self.session.commit.assert_awaited()

    async def test_remove_subject_raises_not_found(self, admin_user):
        self.svc.repo.get_subjects = AsyncMock(return_value=[])
        with pytest.raises(ResourceNotFoundError):
            await self.svc.remove_subject_assignment(1, 999, admin_user)

    # -- list_teacher_subjects -----------------------------------------

    async def test_list_teacher_subjects_raises_when_not_found(self, admin_user):
        self.svc.repo.get = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.list_teacher_subjects(1, admin_user)

    async def test_list_teacher_subjects_returns_list(self, admin_user):
        teacher = make_teacher()
        self.svc.repo.get = AsyncMock(return_value=teacher)
        subjects = [make_teacher_subject(id=i) for i in (10, 11)]
        self.svc.repo.get_subjects = AsyncMock(return_value=subjects)
        with patch(
            "app.modules.hr.services.teacher_service.TeacherSubjectResponse.model_validate",
            return_value=MagicMock(),
        ):
            result = await self.svc.list_teacher_subjects(1, admin_user)
        assert len(result) == 2

    # -- get_teacher_by_user_id ----------------------------------------

    async def test_get_teacher_by_user_id_returns_response(self, admin_user):
        teacher = make_teacher()
        self.svc.repo.get_by_user_id = AsyncMock(return_value=teacher)
        with patch(
            "app.modules.hr.services.teacher_service.TeacherResponse.model_validate",
            return_value=MagicMock(),
        ):
            result = await self.svc.get_teacher_by_user_id(uuid4(), admin_user)
        assert result is not None

    async def test_get_teacher_by_user_id_raises_not_found(self, admin_user):
        self.svc.repo.get_by_user_id = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.get_teacher_by_user_id(uuid4(), admin_user)

    # -- list_employment_statuses --------------------------------------

    async def test_list_employment_statuses_returns_list(self, admin_user):
        statuses = [make_employment_status(status_id=i) for i in (1, 2)]
        self.svc.repo.list_statuses = AsyncMock(return_value=statuses)
        with patch(
            "app.modules.hr.services.teacher_service.EmploymentStatusResponse.model_validate",
            return_value=MagicMock(),
        ):
            result = await self.svc.list_employment_statuses(admin_user)
        assert len(result) == 2

    # -- create_employment_status --------------------------------------

    async def test_create_employment_status_raises_permission_for_non_admin(self, staff_user):
        data = MagicMock()
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.create_employment_status(data, staff_user)

    async def test_create_employment_status_success(self, admin_user):
        status = make_employment_status()
        self.svc.repo.create_status = AsyncMock(return_value=status)
        data = MagicMock(status_name="Permanent", description="Full-time", is_active=True)
        with patch(
            "app.modules.hr.services.teacher_service.EmploymentStatusResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.create_employment_status(data, admin_user)
        self.session.commit.assert_awaited()

    # -- update_employment_status --------------------------------------

    async def test_update_employment_status_raises_permission_for_non_admin(self, staff_user):
        data = MagicMock()
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.update_employment_status(1, data, staff_user)

    async def test_update_employment_status_raises_not_found(self, admin_user):
        self.svc.repo.update_status = AsyncMock(return_value=None)
        data = MagicMock()
        data.model_dump.return_value = {"status_name": "X"}
        with pytest.raises(ResourceNotFoundError):
            await self.svc.update_employment_status(999, data, admin_user)

    async def test_update_employment_status_success(self, admin_user):
        status = make_employment_status()
        self.svc.repo.update_status = AsyncMock(return_value=status)
        data = MagicMock()
        data.model_dump.return_value = {"status_name": "Updated"}
        with patch(
            "app.modules.hr.services.teacher_service.EmploymentStatusResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.update_employment_status(1, data, admin_user)
        self.session.commit.assert_awaited()


# =====================================================================
#  AttendanceService
# =====================================================================


class TestAttendanceService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.hr.services.attendance_service import AttendanceService

        self.session = mock_session
        self.svc = AttendanceService(mock_session)
        self.svc.repo = AsyncMock()

    # -- create_shift --------------------------------------------------

    async def test_create_shift_raises_permission_denied_for_non_admin(self, staff_user):
        data = MagicMock()
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.create_shift(data, staff_user)

    async def test_create_shift_success(self, admin_user):
        shift = make_shift()
        self.svc.repo.create_shift = AsyncMock(return_value=shift)
        data = MagicMock()
        with patch(
            "app.modules.hr.services.attendance_service.StaffShiftResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.create_shift(data, admin_user)
        self.session.commit.assert_awaited()

    # -- assign_shift --------------------------------------------------

    async def test_assign_shift_raises_when_shift_not_found(self, admin_user):
        self.svc.repo.get_shift = AsyncMock(return_value=None)
        data = MagicMock(shift_id=99, user_id=uuid4(), effective_from=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.assign_shift(data, admin_user)

    async def test_assign_shift_success(self, admin_user):
        shift = make_shift()
        self.svc.repo.get_shift = AsyncMock(return_value=shift)
        assignment = make_shift_assignment()
        self.svc.repo.assign_shift_to_user = AsyncMock(return_value=assignment)
        data = MagicMock(shift_id=1, user_id=uuid4(), effective_from=None)
        with patch(
            "app.modules.hr.services.attendance_service.ShiftAssignmentResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.assign_shift(data, admin_user)
        self.session.commit.assert_awaited()

    # -- check_in ------------------------------------------------------

    async def test_check_in_raises_when_already_checked_in_today(self, admin_user):
        existing = make_attendance(
            check_in_time=dt.datetime(2026, 2, 27, 8, 0, tzinfo=dt.timezone.utc),
        )
        self.svc.repo.get_or_create_attendance = AsyncMock(
            return_value=(existing, False),
        )
        with pytest.raises(InvalidDataError, match="Already checked in"):
            await self.svc.check_in(admin_user)

    async def test_check_in_creates_late_arrival_when_late(self, admin_user):
        """Check that late arrival is recorded when check-in exceeds grace period."""
        today = dt.datetime.now(dt.timezone.utc).date()
        fresh = make_attendance(check_in_time=None)
        self.svc.repo.get_or_create_attendance = AsyncMock(
            return_value=(fresh, True),
        )
        shift = make_shift(start_time=dt.time(8, 0), grace_period_minutes=10)
        sa = make_shift_assignment(shift=shift)
        self.svc.repo.get_user_shift = AsyncMock(return_value=sa)
        self.svc.repo.update_attendance = AsyncMock()
        self.svc.repo.create_late_arrival = AsyncMock()
        self.svc.repo.get_attendance_by_date = AsyncMock(
            return_value=make_attendance(),
        )
        # 30 minutes late (8:30 vs 8:00 start + 10min grace = 8:10)
        late_time = dt.datetime.combine(today, dt.time(8, 30), tzinfo=dt.timezone.utc)
        with patch(
            "app.modules.hr.services.attendance_service.StaffAttendanceResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.check_in(admin_user, check_in_time=late_time)
        self.svc.repo.create_late_arrival.assert_awaited()
        self.session.commit.assert_awaited()

    async def test_check_in_no_late_arrival_when_on_time(self, admin_user):
        fresh = make_attendance(check_in_time=None)
        self.svc.repo.get_or_create_attendance = AsyncMock(
            return_value=(fresh, True),
        )
        shift = make_shift(start_time=dt.time(8, 0), grace_period_minutes=10)
        sa = make_shift_assignment(shift=shift)
        self.svc.repo.get_user_shift = AsyncMock(return_value=sa)
        self.svc.repo.update_attendance = AsyncMock()
        self.svc.repo.get_attendance_by_date = AsyncMock(
            return_value=make_attendance(),
        )
        on_time = dt.datetime(2026, 2, 27, 8, 5, tzinfo=dt.timezone.utc)
        with patch(
            "app.modules.hr.services.attendance_service.StaffAttendanceResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.check_in(admin_user, check_in_time=on_time)
        self.svc.repo.create_late_arrival.assert_not_awaited()

    async def test_check_in_marks_on_time_without_shift(self, admin_user):
        fresh = make_attendance(check_in_time=None)
        self.svc.repo.get_or_create_attendance = AsyncMock(
            return_value=(fresh, True),
        )
        self.svc.repo.get_user_shift = AsyncMock(return_value=None)
        self.svc.repo.update_attendance = AsyncMock()
        self.svc.repo.get_attendance_by_date = AsyncMock(
            return_value=make_attendance(),
        )
        with patch(
            "app.modules.hr.services.attendance_service.StaffAttendanceResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.check_in(admin_user)
        self.svc.repo.create_late_arrival.assert_not_awaited()

    # -- check_out -----------------------------------------------------

    async def test_check_out_raises_when_no_check_in(self, admin_user):
        self.svc.repo.get_attendance_by_date = AsyncMock(return_value=None)
        with pytest.raises(InvalidDataError, match="No check-in found"):
            await self.svc.check_out(admin_user)

    async def test_check_out_raises_when_check_in_is_none(self, admin_user):
        att = make_attendance(check_in_time=None)
        self.svc.repo.get_attendance_by_date = AsyncMock(return_value=att)
        with pytest.raises(InvalidDataError, match="No check-in found"):
            await self.svc.check_out(admin_user)

    async def test_check_out_raises_when_already_checked_out(self, admin_user):
        att = make_attendance(
            check_in_time=dt.datetime(2026, 2, 27, 8, 0, tzinfo=dt.timezone.utc),
            check_out_time=dt.datetime(2026, 2, 27, 16, 0, tzinfo=dt.timezone.utc),
        )
        self.svc.repo.get_attendance_by_date = AsyncMock(return_value=att)
        with pytest.raises(InvalidDataError, match="Already checked out"):
            await self.svc.check_out(admin_user)

    async def test_check_out_raises_when_checkout_before_checkin(self, admin_user):
        att = make_attendance(
            check_in_time=dt.datetime(2026, 2, 27, 8, 0, tzinfo=dt.timezone.utc),
            check_out_time=None,
        )
        self.svc.repo.get_attendance_by_date = AsyncMock(return_value=att)
        early = dt.datetime(2026, 2, 27, 7, 0, tzinfo=dt.timezone.utc)
        with pytest.raises(InvalidDataError, match="after check-in"):
            await self.svc.check_out(admin_user, check_out_time=early)

    async def test_check_out_success_commits(self, admin_user):
        att = make_attendance(
            check_in_time=dt.datetime(2026, 2, 27, 8, 0, tzinfo=dt.timezone.utc),
            check_out_time=None,
        )
        self.svc.repo.get_attendance_by_date = AsyncMock(return_value=att)
        self.svc.repo.update_attendance = AsyncMock()
        self.svc.repo.get_user_shift = AsyncMock(return_value=None)
        checkout = dt.datetime(2026, 2, 27, 16, 0, tzinfo=dt.timezone.utc)
        # After commit, re-fetch returns updated record
        self.svc.repo.get_attendance_by_date = AsyncMock(return_value=att)
        with patch(
            "app.modules.hr.services.attendance_service.StaffAttendanceResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.check_out(admin_user, check_out_time=checkout)
        self.session.commit.assert_awaited()

    # -- get_daily_summary ---------------------------------------------

    async def test_get_daily_summary_returns_correct_counts(self, admin_user):
        records = [
            make_attendance(status="present"),
            make_attendance(status="present"),
            make_attendance(status="absent"),
            make_attendance(status="half_day"),
        ]
        self.svc.repo.get_daily_attendance = AsyncMock(return_value=records)
        result = await self.svc.get_daily_summary(dt.date.today(), admin_user)
        assert result.present_count == 2
        assert result.absent_count == 1
        assert result.half_day_count == 1

    # -- get_monthly_stats ---------------------------------------------

    async def test_monthly_stats_raises_permission_for_non_admin_viewing_others(
        self, staff_user,
    ):
        other_uid = uuid4()
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.get_monthly_stats(other_uid, 2, 2026, staff_user)

    async def test_monthly_stats_allows_staff_to_view_own(self, staff_user):
        uid = UUID(staff_user["user_id"])
        records = [make_attendance(status="present", is_late=False, work_duration_minutes=480)]
        self.svc.repo.get_monthly_stats_raw = AsyncMock(return_value=records)
        result = await self.svc.get_monthly_stats(uid, 2, 2026, staff_user)
        assert result.present_days == 1

    # -- list_late_arrivals --------------------------------------------

    async def test_list_late_arrivals_forces_own_user_for_non_admin(self, staff_user):
        self.svc.repo.list_late_arrivals = AsyncMock(return_value=[])
        with patch(
            "app.modules.hr.services.attendance_service.StaffLateArrivalResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.list_late_arrivals(staff_user, user_id=uuid4())
        call_args = self.svc.repo.list_late_arrivals.call_args
        assert str(call_args[0][1]) == staff_user["user_id"]

    async def test_list_late_arrivals_allows_admin_to_filter(self, admin_user):
        target = uuid4()
        self.svc.repo.list_late_arrivals = AsyncMock(return_value=[])
        with patch(
            "app.modules.hr.services.attendance_service.StaffLateArrivalResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.list_late_arrivals(admin_user, user_id=target)
        call_args = self.svc.repo.list_late_arrivals.call_args
        assert call_args[0][1] == target

    # -- excuse_late ---------------------------------------------------

    async def test_excuse_late_raises_permission_for_non_admin(self, staff_user):
        data = MagicMock(reason="Traffic")
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.excuse_late(1, data, staff_user)

    async def test_excuse_late_raises_not_found(self, admin_user):
        self.svc.repo.excuse_late_arrival = AsyncMock(return_value=None)
        data = MagicMock(reason="Traffic")
        with pytest.raises(ResourceNotFoundError):
            await self.svc.excuse_late(999, data, admin_user)

    async def test_excuse_late_success(self, admin_user):
        la = make_late_arrival(is_excused=True)
        self.svc.repo.excuse_late_arrival = AsyncMock(return_value=la)
        data = MagicMock(reason="Traffic")
        with patch(
            "app.modules.hr.services.attendance_service.StaffLateArrivalResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.excuse_late(1, data, admin_user)
        self.session.commit.assert_awaited()

    # -- mark_attendance_manual ----------------------------------------

    async def test_mark_attendance_manual_raises_permission_for_non_admin(self, staff_user):
        data = MagicMock()
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.mark_attendance_manual(data, staff_user)

    async def test_mark_attendance_manual_success(self, admin_user):
        att = make_attendance()
        self.svc.repo.get_or_create_attendance = AsyncMock(
            return_value=(att, True),
        )
        self.svc.repo.update_attendance = AsyncMock()
        self.svc.repo.get_attendance_by_date = AsyncMock(return_value=att)
        data = MagicMock(
            user_id=uuid4(), attendance_date=dt.date.today(),
            status="present", remarks=None,
        )
        with patch(
            "app.modules.hr.services.attendance_service.StaffAttendanceResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.mark_attendance_manual(data, admin_user)
        self.session.commit.assert_awaited()


# =====================================================================
#  LeaveAndDevelopmentService
# =====================================================================


class TestLeaveAndDevelopmentService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.hr.services.leave_service import LeaveAndDevelopmentService

        self.session = mock_session
        self.svc = LeaveAndDevelopmentService(mock_session)
        self.svc.repo = AsyncMock()

    # -- apply_for_leave -----------------------------------------------

    async def test_apply_leave_raises_on_overlapping_pending(self, admin_user):
        existing = make_leave(
            user_id=UUID(admin_user["user_id"]),
            status="pending",
            start_date=dt.date(2026, 1, 1),
            end_date=dt.date(2026, 1, 10),
        )
        self.svc.repo.list_leaves = AsyncMock(return_value=[existing])
        data = MagicMock(
            start_date=dt.date(2026, 1, 8),
            end_date=dt.date(2026, 1, 15),
            leave_type="sick",
            reason=None,
        )
        with pytest.raises(InvalidDataError, match="already have a leave"):
            await self.svc.apply_for_leave(data, admin_user)

    async def test_apply_leave_raises_on_overlapping_approved(self, admin_user):
        existing = make_leave(
            user_id=UUID(admin_user["user_id"]),
            status="approved",
            start_date=dt.date(2026, 1, 1),
            end_date=dt.date(2026, 1, 10),
        )
        self.svc.repo.list_leaves = AsyncMock(return_value=[existing])
        data = MagicMock(
            start_date=dt.date(2026, 1, 5),
            end_date=dt.date(2026, 1, 7),
            leave_type="casual",
            reason=None,
        )
        with pytest.raises(InvalidDataError):
            await self.svc.apply_for_leave(data, admin_user)

    async def test_apply_leave_succeeds_when_no_overlap(self, admin_user):
        existing = make_leave(
            user_id=UUID(admin_user["user_id"]),
            status="approved",
            start_date=dt.date(2026, 1, 1),
            end_date=dt.date(2026, 1, 5),
        )
        self.svc.repo.list_leaves = AsyncMock(return_value=[existing])
        new_leave = make_leave(id=2)
        self.svc.repo.create_leave = AsyncMock(return_value=new_leave)
        data = MagicMock(
            start_date=dt.date(2026, 1, 10),
            end_date=dt.date(2026, 1, 15),
            leave_type="casual",
            reason=None,
        )
        with patch(
            "app.modules.hr.services.leave_service.StaffLeaveResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.apply_for_leave(data, admin_user)
        self.svc.repo.create_leave.assert_awaited()
        self.session.commit.assert_awaited()

    async def test_apply_leave_school_id_from_current_user(self, admin_user):
        self.svc.repo.list_leaves = AsyncMock(return_value=[])
        new_leave = make_leave()
        self.svc.repo.create_leave = AsyncMock(return_value=new_leave)
        data = MagicMock(
            start_date=dt.date(2026, 3, 1), end_date=dt.date(2026, 3, 2),
            leave_type="sick", reason=None,
        )
        with patch(
            "app.modules.hr.services.leave_service.StaffLeaveResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.apply_for_leave(data, admin_user)
        call_kwargs = self.svc.repo.create_leave.call_args[1]
        assert call_kwargs["school_id"] == 42

    # -- approve_leave -------------------------------------------------

    async def test_approve_leave_raises_permission_for_non_admin(self, staff_user):
        data = MagicMock()
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.approve_leave(1, data, staff_user)

    async def test_approve_leave_raises_when_not_found(self, admin_user):
        self.svc.repo.get_leave = AsyncMock(return_value=None)
        data = MagicMock()
        with pytest.raises(ResourceNotFoundError):
            await self.svc.approve_leave(999, data, admin_user)

    async def test_approve_leave_raises_when_not_pending(self, admin_user):
        leave = make_leave(status="approved")
        self.svc.repo.get_leave = AsyncMock(return_value=leave)
        data = MagicMock()
        with pytest.raises(InvalidDataError, match="not in pending"):
            await self.svc.approve_leave(1, data, admin_user)

    async def test_approve_leave_success(self, admin_user):
        leave = make_leave(status="pending")
        self.svc.repo.get_leave = AsyncMock(return_value=leave)
        updated = make_leave(status="approved")
        self.svc.repo.update_leave_status = AsyncMock(return_value=updated)
        data = MagicMock()
        with patch(
            "app.modules.hr.services.leave_service.StaffLeaveResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.approve_leave(1, data, admin_user)
        call_kwargs = self.svc.repo.update_leave_status.call_args[1]
        assert call_kwargs["status"] == "approved"
        assert str(call_kwargs["approved_by"]) == admin_user["user_id"]
        self.session.commit.assert_awaited()

    # -- reject_leave --------------------------------------------------

    async def test_reject_leave_raises_when_not_pending(self, admin_user):
        leave = make_leave(status="rejected")
        self.svc.repo.get_leave = AsyncMock(return_value=leave)
        data = MagicMock()
        with pytest.raises(InvalidDataError):
            await self.svc.reject_leave(1, data, admin_user)

    async def test_reject_leave_success(self, admin_user):
        leave = make_leave(status="pending")
        self.svc.repo.get_leave = AsyncMock(return_value=leave)
        updated = make_leave(status="rejected")
        self.svc.repo.update_leave_status = AsyncMock(return_value=updated)
        data = MagicMock()
        with patch(
            "app.modules.hr.services.leave_service.StaffLeaveResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.reject_leave(1, data, admin_user)
        self.session.commit.assert_awaited()

    # -- cancel_leave --------------------------------------------------

    async def test_cancel_leave_raises_when_not_owner(self, staff_user):
        leave = make_leave(user_id=uuid4(), status="pending")  # different user
        self.svc.repo.get_leave = AsyncMock(return_value=leave)
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.cancel_leave(1, staff_user)

    async def test_cancel_leave_raises_when_not_pending(self, staff_user):
        leave = make_leave(
            user_id=UUID(staff_user["user_id"]), status="approved",
        )
        self.svc.repo.get_leave = AsyncMock(return_value=leave)
        with pytest.raises(InvalidDataError, match="pending"):
            await self.svc.cancel_leave(1, staff_user)

    async def test_cancel_leave_success(self, staff_user):
        leave = make_leave(
            user_id=UUID(staff_user["user_id"]), status="pending",
        )
        self.svc.repo.get_leave = AsyncMock(return_value=leave)
        updated = make_leave(status="cancelled")
        self.svc.repo.update_leave_status = AsyncMock(return_value=updated)
        with patch(
            "app.modules.hr.services.leave_service.StaffLeaveResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.cancel_leave(1, staff_user)
        call_kwargs = self.svc.repo.update_leave_status.call_args[1]
        assert call_kwargs["status"] == "cancelled"
        self.session.commit.assert_awaited()

    # -- log_development_activity --------------------------------------

    async def test_log_development_activity_commits(self, admin_user):
        activity = make_development_activity()
        self.svc.repo.create_development = AsyncMock(return_value=activity)
        data = MagicMock()
        data.model_dump.return_value = {"activity_type": "workshop", "title": "AI"}
        with patch(
            "app.modules.hr.services.leave_service.ProfessionalDevelopmentResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.log_development_activity(data, admin_user)
        self.session.commit.assert_awaited()

    # -- list_development_activities -----------------------------------

    async def test_list_development_own_user(self, staff_user):
        activities = [make_development_activity(id=i) for i in (1, 2)]
        self.svc.repo.list_development = AsyncMock(return_value=activities)
        with patch(
            "app.modules.hr.services.leave_service.ProfessionalDevelopmentResponse.model_validate",
            return_value=MagicMock(),
        ):
            result = await self.svc.list_development_activities(staff_user)
        assert len(result) == 2
        # Called with caller_id as target since user_id=None
        call_kwargs = self.svc.repo.list_development.call_args
        assert call_kwargs[0][0] == staff_user["school_id"]

    async def test_list_development_admin_can_view_others(self, admin_user):
        other_user_id = uuid4()
        activities = [make_development_activity()]
        self.svc.repo.list_development = AsyncMock(return_value=activities)
        with patch(
            "app.modules.hr.services.leave_service.ProfessionalDevelopmentResponse.model_validate",
            return_value=MagicMock(),
        ):
            result = await self.svc.list_development_activities(
                admin_user, user_id=other_user_id,
            )
        assert len(result) == 1

    async def test_list_development_non_admin_cannot_view_others(self, staff_user):
        other_user_id = uuid4()
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.list_development_activities(
                staff_user, user_id=other_user_id,
            )

    # -- create_feedback_cycle -----------------------------------------

    async def test_create_feedback_cycle_raises_permission_for_non_admin(self, staff_user):
        data = MagicMock()
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.create_feedback_cycle(data, staff_user)

    async def test_create_feedback_cycle_success(self, admin_user):
        cycle = make_feedback_cycle()
        self.svc.repo.create_feedback_cycle = AsyncMock(return_value=cycle)
        data = MagicMock(
            cycle_name="Q1 2026", start_date=dt.date(2026, 1, 1),
            end_date=dt.date(2026, 3, 31), is_active=True,
        )
        with patch(
            "app.modules.hr.services.leave_service.FeedbackCycleResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.create_feedback_cycle(data, admin_user)
        self.session.commit.assert_awaited()

    # -- list_feedback_cycles ------------------------------------------

    async def test_list_feedback_cycles_returns_list(self, admin_user):
        cycles = [make_feedback_cycle(id=i) for i in (1, 2)]
        self.svc.repo.list_feedback_cycles = AsyncMock(return_value=cycles)
        with patch(
            "app.modules.hr.services.leave_service.FeedbackCycleResponse.model_validate",
            return_value=MagicMock(),
        ):
            result = await self.svc.list_feedback_cycles(admin_user)
        assert len(result) == 2

    # -- get_active_feedback_cycle -------------------------------------

    async def test_get_active_feedback_cycle_found(self, admin_user):
        cycle = make_feedback_cycle(is_active=True)
        self.svc.repo.get_active_cycle = AsyncMock(return_value=cycle)
        with patch(
            "app.modules.hr.services.leave_service.FeedbackCycleResponse.model_validate",
            return_value=MagicMock(),
        ):
            result = await self.svc.get_active_feedback_cycle(admin_user)
        assert result is not None

    async def test_get_active_feedback_cycle_raises_not_found(self, admin_user):
        self.svc.repo.get_active_cycle = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.get_active_feedback_cycle(admin_user)

    # -- update_feedback_cycle -----------------------------------------

    async def test_update_feedback_cycle_raises_permission_for_non_admin(self, staff_user):
        data = MagicMock()
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.update_feedback_cycle(1, data, staff_user)

    async def test_update_feedback_cycle_raises_not_found(self, admin_user):
        self.svc.repo.update_feedback_cycle = AsyncMock(return_value=None)
        data = MagicMock()
        data.model_dump.return_value = {"cycle_name": "X"}
        with pytest.raises(ResourceNotFoundError):
            await self.svc.update_feedback_cycle(999, data, admin_user)

    async def test_update_feedback_cycle_success(self, admin_user):
        cycle = make_feedback_cycle()
        self.svc.repo.update_feedback_cycle = AsyncMock(return_value=cycle)
        data = MagicMock()
        data.model_dump.return_value = {"cycle_name": "Updated"}
        with patch(
            "app.modules.hr.services.leave_service.FeedbackCycleResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.update_feedback_cycle(1, data, admin_user)
        self.session.commit.assert_awaited()

    # -- get_my_feedback_received --------------------------------------

    async def test_get_my_feedback_received_returns_list(self, admin_user):
        feedbacks = [make_feedback(id=i) for i in (1, 2)]
        self.svc.repo.get_feedback_for_reviewee = AsyncMock(return_value=feedbacks)
        with patch(
            "app.modules.hr.services.leave_service.StaffFeedbackResponse.model_validate",
            return_value=MagicMock(),
        ):
            result = await self.svc.get_my_feedback_received(1, admin_user)
        assert len(result) == 2

    # -- get_feedback_given --------------------------------------------

    async def test_get_feedback_given_returns_list(self, admin_user):
        feedbacks = [make_feedback(id=i) for i in (1, 2)]
        self.svc.repo.get_feedback_by_reviewer = AsyncMock(return_value=feedbacks)
        with patch(
            "app.modules.hr.services.leave_service.StaffFeedbackResponse.model_validate",
            return_value=MagicMock(),
        ):
            result = await self.svc.get_feedback_given(1, admin_user)
        assert len(result) == 2

    # -- submit_feedback -----------------------------------------------

    async def test_submit_feedback_raises_when_cycle_not_active(self, admin_user):
        cycle = make_feedback_cycle(is_active=False)
        self.svc.repo.get_feedback_cycle = AsyncMock(return_value=cycle)
        data = MagicMock(cycle_id=1, feedback_type="peer", reviewee_id=uuid4(),
                         ratings=None, qualitative_feedback=None)
        with pytest.raises(InvalidDataError, match="not active"):
            await self.svc.submit_feedback(data, admin_user)

    async def test_submit_feedback_injects_reviewer_from_current_user(self, admin_user):
        cycle = make_feedback_cycle(is_active=True)
        self.svc.repo.get_feedback_cycle = AsyncMock(return_value=cycle)
        fb = make_feedback()
        self.svc.repo.submit_feedback = AsyncMock(return_value=fb)
        data = MagicMock(
            cycle_id=1, feedback_type="peer", reviewee_id=uuid4(),
            ratings={"q": 5}, qualitative_feedback="Good",
        )
        with patch(
            "app.modules.hr.services.leave_service.StaffFeedbackResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.submit_feedback(data, admin_user)
        call_kwargs = self.svc.repo.submit_feedback.call_args[1]
        assert str(call_kwargs["reviewer_id"]) == admin_user["user_id"]

    async def test_submit_feedback_self_review_enforces_reviewee_is_self(self, admin_user):
        cycle = make_feedback_cycle(is_active=True)
        self.svc.repo.get_feedback_cycle = AsyncMock(return_value=cycle)
        data = MagicMock(
            cycle_id=1, feedback_type="self",
            reviewee_id=uuid4(),  # different from current_user
            ratings=None, qualitative_feedback=None,
        )
        with pytest.raises(InvalidDataError, match="Self-feedback"):
            await self.svc.submit_feedback(data, admin_user)

    # -- update_development_activity -----------------------------------

    async def test_update_development_raises_permission_for_non_owner(self, staff_user):
        other_user = uuid4()
        activity = make_development_activity(id=1, user_id=other_user)
        self.svc.repo.list_development = AsyncMock(return_value=[activity])
        data = MagicMock()
        data.model_dump.return_value = {"notes": "updated"}
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.update_development_activity(1, data, staff_user)

    async def test_update_development_allows_admin(self, admin_user):
        other_user = uuid4()
        activity = make_development_activity(id=1, user_id=other_user)
        self.svc.repo.list_development = AsyncMock(return_value=[activity])
        updated = make_development_activity(id=1)
        self.svc.repo.update_development = AsyncMock(return_value=updated)
        data = MagicMock()
        data.model_dump.return_value = {"notes": "updated"}
        with patch(
            "app.modules.hr.services.leave_service.ProfessionalDevelopmentResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.update_development_activity(1, data, admin_user)
        self.svc.repo.update_development.assert_awaited()


# =====================================================================
#  CollaborationService
# =====================================================================


class TestCollaborationService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.hr.services.collaboration_service import CollaborationService

        self.session = mock_session
        self.svc = CollaborationService(mock_session)
        self.svc.repo = AsyncMock()

    # -- update_post ---------------------------------------------------

    async def test_update_post_raises_permission_when_not_owner_not_admin(self, staff_user):
        post = make_wall_post(posted_by=str(uuid4()))
        self.svc.repo.get_post = AsyncMock(return_value=post)
        data = MagicMock()
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.update_post(1, data, staff_user)

    async def test_update_post_allows_admin_to_edit_others_post(self, admin_user):
        post = make_wall_post(posted_by=str(uuid4()))
        self.svc.repo.get_post = AsyncMock(return_value=post)
        self.svc.repo.update_post = AsyncMock()
        self.svc.repo.get_like_count = AsyncMock(return_value=0)
        data = MagicMock()
        data.model_dump.return_value = {"content": "edited"}
        with patch(
            "app.modules.hr.services.collaboration_service.StaffWallPostResponse.model_validate",
            return_value=MagicMock(like_count=0, comment_count=0),
        ):
            await self.svc.update_post(1, data, admin_user)
        self.svc.repo.update_post.assert_awaited()

    async def test_update_post_allows_owner(self, staff_user):
        post = make_wall_post(posted_by=staff_user["user_id"])
        self.svc.repo.get_post = AsyncMock(return_value=post)
        self.svc.repo.update_post = AsyncMock()
        self.svc.repo.get_like_count = AsyncMock(return_value=0)
        data = MagicMock()
        data.model_dump.return_value = {"content": "edited"}
        with patch(
            "app.modules.hr.services.collaboration_service.StaffWallPostResponse.model_validate",
            return_value=MagicMock(like_count=0, comment_count=0),
        ):
            await self.svc.update_post(1, data, staff_user)
        self.svc.repo.update_post.assert_awaited()

    # -- pin_post ------------------------------------------------------

    async def test_pin_post_raises_permission_for_non_admin(self, staff_user):
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.pin_post(1, True, staff_user)

    # -- toggle_like ---------------------------------------------------

    async def test_toggle_like_raises_when_post_not_found(self, admin_user):
        self.svc.repo.get_post = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.toggle_like(1, admin_user)

    async def test_toggle_like_returns_liked_true_when_added(self, admin_user):
        post = make_wall_post()
        self.svc.repo.get_post = AsyncMock(return_value=post)
        self.svc.repo.toggle_like = AsyncMock(return_value=True)
        self.svc.repo.get_like_count = AsyncMock(return_value=5)
        result = await self.svc.toggle_like(1, admin_user)
        assert result.liked is True
        assert result.like_count == 5
        self.session.commit.assert_awaited()

    async def test_toggle_like_returns_liked_false_when_removed(self, admin_user):
        post = make_wall_post()
        self.svc.repo.get_post = AsyncMock(return_value=post)
        self.svc.repo.toggle_like = AsyncMock(return_value=False)
        self.svc.repo.get_like_count = AsyncMock(return_value=4)
        result = await self.svc.toggle_like(1, admin_user)
        assert result.liked is False
        assert result.like_count == 4

    # -- update_task_status --- state machine --------------------------

    async def test_update_task_status_raises_when_not_assignee_not_admin(self, staff_user):
        task = make_task(assigned_to=str(uuid4()), assigned_by=str(uuid4()))
        self.svc.repo.get_task = AsyncMock(return_value=task)
        data = MagicMock(status="in_progress")
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.update_task_status(1, data, staff_user)

    async def test_update_task_status_raises_on_invalid_transition(self, admin_user):
        task = make_task(status="completed", assigned_to=admin_user["user_id"])
        self.svc.repo.get_task = AsyncMock(return_value=task)
        data = MagicMock(status="in_progress")
        with pytest.raises(InvalidDataError, match="Invalid status transition"):
            await self.svc.update_task_status(1, data, admin_user)

    async def test_task_transition_assigned_to_in_progress_valid(self, admin_user):
        task = make_task(status="assigned", assigned_to=admin_user["user_id"])
        self.svc.repo.get_task = AsyncMock(return_value=task)
        result_task = make_task(status="in_progress")
        self.svc.repo.update_task_status = AsyncMock(return_value=result_task)
        data = MagicMock(status="in_progress")
        with patch(
            "app.modules.hr.services.collaboration_service.StaffTaskResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.update_task_status(1, data, admin_user)
        call_args = self.svc.repo.update_task_status.call_args
        assert call_args[0][2] == "in_progress"
        # completed_at should be None (not completed)
        assert call_args[1]["completed_at"] is None

    async def test_task_transition_assigned_to_cancelled_valid(self, admin_user):
        task = make_task(status="assigned", assigned_to=admin_user["user_id"])
        self.svc.repo.get_task = AsyncMock(return_value=task)
        result_task = make_task(status="cancelled")
        self.svc.repo.update_task_status = AsyncMock(return_value=result_task)
        data = MagicMock(status="cancelled")
        with patch(
            "app.modules.hr.services.collaboration_service.StaffTaskResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.update_task_status(1, data, admin_user)
        self.session.commit.assert_awaited()

    async def test_task_transition_in_progress_to_completed_valid(self, admin_user):
        task = make_task(status="in_progress", assigned_to=admin_user["user_id"])
        self.svc.repo.get_task = AsyncMock(return_value=task)
        result_task = make_task(status="completed")
        self.svc.repo.update_task_status = AsyncMock(return_value=result_task)
        data = MagicMock(status="completed")
        with patch(
            "app.modules.hr.services.collaboration_service.StaffTaskResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.update_task_status(1, data, admin_user)
        call_kwargs = self.svc.repo.update_task_status.call_args[1]
        assert call_kwargs["completed_at"] is not None

    async def test_task_transition_in_progress_to_cancelled_valid(self, admin_user):
        task = make_task(status="in_progress", assigned_to=admin_user["user_id"])
        self.svc.repo.get_task = AsyncMock(return_value=task)
        result_task = make_task(status="cancelled")
        self.svc.repo.update_task_status = AsyncMock(return_value=result_task)
        data = MagicMock(status="cancelled")
        with patch(
            "app.modules.hr.services.collaboration_service.StaffTaskResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.update_task_status(1, data, admin_user)
        self.session.commit.assert_awaited()

    async def test_task_transition_assigned_to_completed_invalid(self, admin_user):
        task = make_task(status="assigned", assigned_to=admin_user["user_id"])
        self.svc.repo.get_task = AsyncMock(return_value=task)
        data = MagicMock(status="completed")
        with pytest.raises(InvalidDataError):
            await self.svc.update_task_status(1, data, admin_user)

    async def test_task_transition_completed_to_cancelled_invalid(self, admin_user):
        task = make_task(status="completed", assigned_to=admin_user["user_id"])
        self.svc.repo.get_task = AsyncMock(return_value=task)
        data = MagicMock(status="cancelled")
        with pytest.raises(InvalidDataError):
            await self.svc.update_task_status(1, data, admin_user)

    async def test_task_transition_cancelled_to_anything_invalid(self, admin_user):
        task = make_task(status="cancelled", assigned_to=admin_user["user_id"])
        self.svc.repo.get_task = AsyncMock(return_value=task)
        data = MagicMock(status="in_progress")
        with pytest.raises(InvalidDataError):
            await self.svc.update_task_status(1, data, admin_user)

    # -- update_task ---------------------------------------------------

    async def test_update_task_raises_when_not_creator_not_admin(self, staff_user):
        task = make_task(assigned_by=str(uuid4()))
        self.svc.repo.get_task = AsyncMock(return_value=task)
        data = MagicMock()
        data.model_dump.return_value = {"title": "New"}
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.update_task(1, data, staff_user)

    async def test_update_task_allows_creator(self, staff_user):
        task = make_task(assigned_by=staff_user["user_id"])
        self.svc.repo.get_task = AsyncMock(return_value=task)
        updated = make_task()
        self.svc.repo.update_task = AsyncMock(return_value=updated)
        data = MagicMock()
        data.model_dump.return_value = {"title": "Updated"}
        with patch(
            "app.modules.hr.services.collaboration_service.StaffTaskResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.update_task(1, data, staff_user)
        self.svc.repo.update_task.assert_awaited()

    # -- assign_inventory ----------------------------------------------

    async def test_assign_inventory_raises_permission_for_non_admin(self, staff_user):
        data = MagicMock()
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.assign_inventory(data, staff_user)

    async def test_assign_inventory_success(self, admin_user):
        assignment = make_inventory_assignment()
        self.svc.repo.create_inventory_assignment = AsyncMock(return_value=assignment)
        data = MagicMock(
            user_id=uuid4(), inventory_item_id=1,
            inventory_serial_number="SN-001", assigned_date=None,
        )
        with patch(
            "app.modules.hr.services.collaboration_service.StaffInventoryAssignmentResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.assign_inventory(data, admin_user)
        self.session.commit.assert_awaited()

    # -- return_inventory ----------------------------------------------

    async def test_return_inventory_raises_when_not_assigned_status(self, admin_user):
        inv = make_inventory_assignment(status="returned")
        self.svc.repo.update_inventory_assignment = AsyncMock(return_value=inv)
        data = MagicMock(return_date=None)
        with pytest.raises(InvalidDataError, match="not in 'assigned'"):
            await self.svc.return_inventory(1, data, admin_user)

    async def test_return_inventory_success(self, admin_user):
        inv = make_inventory_assignment(status="assigned")
        updated = make_inventory_assignment(status="returned")
        # First call: fetch for validation; second call: actual update
        self.svc.repo.update_inventory_assignment = AsyncMock(
            side_effect=[inv, updated],
        )
        data = MagicMock(return_date=dt.date(2026, 2, 27))
        with patch(
            "app.modules.hr.services.collaboration_service.StaffInventoryAssignmentResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.return_inventory(1, data, admin_user)
        self.session.commit.assert_awaited()

    async def test_return_inventory_raises_not_found(self, admin_user):
        self.svc.repo.update_inventory_assignment = AsyncMock(return_value=None)
        data = MagicMock(return_date=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.return_inventory(999, data, admin_user)

    # -- return_inventory permission -----------------------------------

    async def test_return_inventory_raises_permission_for_non_admin(self, staff_user):
        data = MagicMock(return_date=None)
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.return_inventory(1, data, staff_user)

    # -- list_inventory_assignments ------------------------------------

    async def test_list_inventory_assignments_admin_can_filter_any_user(self, admin_user):
        assignments = [make_inventory_assignment(id=i) for i in (1, 2)]
        self.svc.repo.list_inventory_assignments = AsyncMock(return_value=assignments)
        with patch(
            "app.modules.hr.services.collaboration_service.StaffInventoryAssignmentResponse.model_validate",
            return_value=MagicMock(),
        ):
            result = await self.svc.list_inventory_assignments(
                admin_user, user_id=uuid4(),
            )
        assert len(result) == 2

    async def test_list_inventory_assignments_non_admin_forced_to_own(self, staff_user):
        assignments = [make_inventory_assignment()]
        self.svc.repo.list_inventory_assignments = AsyncMock(return_value=assignments)
        with patch(
            "app.modules.hr.services.collaboration_service.StaffInventoryAssignmentResponse.model_validate",
            return_value=MagicMock(),
        ):
            result = await self.svc.list_inventory_assignments(staff_user)
        # Should have been called with current_user's user_id
        call_kwargs = self.svc.repo.list_inventory_assignments.call_args[1]
        assert call_kwargs["user_id"] == staff_user["user_id"]
        assert len(result) == 1

    # -- create_post ---------------------------------------------------

    async def test_create_post_commits(self, admin_user):
        post = make_wall_post()
        self.svc.repo.create_post = AsyncMock(return_value=post)
        data = MagicMock(
            post_type="announcement", content="Hello",
            image_urls=None, document_urls=None,
            visibility="all", target_department=None, is_pinned=False,
        )
        with patch(
            "app.modules.hr.services.collaboration_service.StaffWallPostResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.create_post(data, admin_user)
        self.session.commit.assert_awaited()
        self.svc.repo.create_post.assert_awaited_once()

    # -- delete_post ---------------------------------------------------

    async def test_delete_post_raises_not_found(self, admin_user):
        self.svc.repo.get_post = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.delete_post(999, admin_user)

    async def test_delete_post_raises_permission_when_not_owner_not_admin(self, staff_user):
        post = make_wall_post(posted_by=str(uuid4()))
        self.svc.repo.get_post = AsyncMock(return_value=post)
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.delete_post(1, staff_user)

    async def test_delete_post_allows_admin(self, admin_user):
        post = make_wall_post(posted_by=str(uuid4()))
        self.svc.repo.get_post = AsyncMock(return_value=post)
        self.svc.repo.delete_post = AsyncMock()
        await self.svc.delete_post(1, admin_user)
        self.session.commit.assert_awaited()

    async def test_delete_post_allows_author(self, staff_user):
        post = make_wall_post(posted_by=staff_user["user_id"])
        self.svc.repo.get_post = AsyncMock(return_value=post)
        self.svc.repo.delete_post = AsyncMock()
        await self.svc.delete_post(1, staff_user)
        self.session.commit.assert_awaited()

    # -- get_post ------------------------------------------------------

    async def test_get_post_returns_response(self, admin_user):
        post = make_wall_post(comments=[])
        self.svc.repo.get_post = AsyncMock(return_value=post)
        self.svc.repo.get_like_count = AsyncMock(return_value=3)
        with patch(
            "app.modules.hr.services.collaboration_service.StaffWallPostResponse.model_validate",
            return_value=MagicMock(like_count=0, comment_count=0),
        ):
            result = await self.svc.get_post(1, admin_user)
        assert result is not None

    async def test_get_post_raises_not_found(self, admin_user):
        self.svc.repo.get_post = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.get_post(999, admin_user)

    # -- list_posts ----------------------------------------------------

    async def test_list_posts_returns_summaries(self, admin_user):
        posts = [make_wall_post(id=i) for i in (1, 2)]
        self.svc.repo.list_posts = AsyncMock(return_value=posts)
        self.svc.repo.get_like_count = AsyncMock(return_value=0)
        with patch(
            "app.modules.hr.services.collaboration_service.StaffWallPostSummary.model_validate",
            return_value=MagicMock(like_count=0, comment_count=0),
        ):
            result = await self.svc.list_posts(admin_user)
        assert len(result) == 2

    # -- add_comment ---------------------------------------------------

    async def test_add_comment_commits(self, admin_user):
        comment_obj = MagicMock(id=1)
        self.svc.repo.add_comment = AsyncMock(return_value=comment_obj)
        data = MagicMock(comment_text="Nice post!")
        with patch(
            "app.modules.hr.services.collaboration_service.StaffWallCommentResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.add_comment(1, data, admin_user)
        self.session.commit.assert_awaited()

    # -- delete_comment ------------------------------------------------

    async def test_delete_comment_raises_not_found(self, admin_user):
        # session.execute returns scalar_one_or_none = None
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = None
        self.session.execute = AsyncMock(return_value=mock_result)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.delete_comment(999, admin_user)

    async def test_delete_comment_raises_permission_when_not_owner_not_admin(self, staff_user):
        comment = MagicMock(
            id=1, school_id=42,
            commented_by=str(uuid4()),
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = comment
        self.session.execute = AsyncMock(return_value=mock_result)
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.delete_comment(1, staff_user)

    async def test_delete_comment_allows_admin(self, admin_user):
        comment = MagicMock(
            id=1, school_id=42,
            commented_by=str(uuid4()),
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = comment
        self.session.execute = AsyncMock(return_value=mock_result)
        self.svc.repo.delete_comment = AsyncMock()
        await self.svc.delete_comment(1, admin_user)
        self.session.commit.assert_awaited()

    async def test_delete_comment_allows_author(self, staff_user):
        comment = MagicMock(
            id=1, school_id=42,
            commented_by=staff_user["user_id"],
        )
        mock_result = MagicMock()
        mock_result.scalar_one_or_none.return_value = comment
        self.session.execute = AsyncMock(return_value=mock_result)
        self.svc.repo.delete_comment = AsyncMock()
        await self.svc.delete_comment(1, staff_user)
        self.session.commit.assert_awaited()

    # -- list_my_tasks -------------------------------------------------

    async def test_list_my_tasks_returns_response(self, admin_user):
        tasks = [make_task(id=i) for i in (1, 2)]
        self.svc.repo.count_tasks = AsyncMock(return_value=2)
        self.svc.repo.list_tasks = AsyncMock(return_value=tasks)
        mock_response = MagicMock(total=2)
        with patch(
            "app.modules.hr.services.collaboration_service.StaffTaskSummary.model_validate",
            return_value=MagicMock(),
        ), patch(
            "app.modules.hr.services.collaboration_service.TaskListResponse",
            return_value=mock_response,
        ):
            result = await self.svc.list_my_tasks(admin_user)
        assert result.total == 2

    # -- list_assigned_tasks -------------------------------------------

    async def test_list_assigned_tasks_returns_response(self, admin_user):
        tasks = [make_task()]
        self.svc.repo.count_tasks = AsyncMock(return_value=1)
        self.svc.repo.list_tasks = AsyncMock(return_value=tasks)
        mock_response = MagicMock(total=1)
        with patch(
            "app.modules.hr.services.collaboration_service.StaffTaskSummary.model_validate",
            return_value=MagicMock(),
        ), patch(
            "app.modules.hr.services.collaboration_service.TaskListResponse",
            return_value=mock_response,
        ):
            result = await self.svc.list_assigned_tasks(admin_user)
        assert result.total == 1

    # -- list_all_tasks ------------------------------------------------

    async def test_list_all_tasks_raises_permission_for_non_admin(self, staff_user):
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.list_all_tasks(staff_user)

    async def test_list_all_tasks_success_for_admin(self, admin_user):
        self.svc.repo.count_tasks = AsyncMock(return_value=0)
        self.svc.repo.list_tasks = AsyncMock(return_value=[])
        mock_response = MagicMock(total=0)
        with patch(
            "app.modules.hr.services.collaboration_service.StaffTaskSummary.model_validate",
            return_value=MagicMock(),
        ), patch(
            "app.modules.hr.services.collaboration_service.TaskListResponse",
            return_value=mock_response,
        ):
            result = await self.svc.list_all_tasks(admin_user)
        assert result.total == 0

    # -- get_task ------------------------------------------------------

    async def test_get_task_raises_not_found(self, admin_user):
        self.svc.repo.get_task = AsyncMock(return_value=None)
        with pytest.raises(ResourceNotFoundError):
            await self.svc.get_task(999, admin_user)

    async def test_get_task_raises_permission_when_not_involved(self, staff_user):
        task = make_task(
            assigned_to=str(uuid4()), assigned_by=str(uuid4()),
        )
        self.svc.repo.get_task = AsyncMock(return_value=task)
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.get_task(1, staff_user)

    async def test_get_task_allows_admin(self, admin_user):
        task = make_task(assigned_to=str(uuid4()), assigned_by=str(uuid4()))
        self.svc.repo.get_task = AsyncMock(return_value=task)
        with patch(
            "app.modules.hr.services.collaboration_service.StaffTaskResponse.model_validate",
            return_value=MagicMock(),
        ):
            result = await self.svc.get_task(1, admin_user)
        assert result is not None

    async def test_get_task_allows_assignee(self, staff_user):
        task = make_task(assigned_to=staff_user["user_id"])
        self.svc.repo.get_task = AsyncMock(return_value=task)
        with patch(
            "app.modules.hr.services.collaboration_service.StaffTaskResponse.model_validate",
            return_value=MagicMock(),
        ):
            result = await self.svc.get_task(1, staff_user)
        assert result is not None

    # -- create_task ---------------------------------------------------

    async def test_create_task_commits_and_returns(self, admin_user):
        task = make_task()
        self.svc.repo.create_task = AsyncMock(return_value=task)
        data = MagicMock(
            title="Do this", description=None, assigned_to=uuid4(),
            priority="medium", due_date=None, attachment_urls=None,
        )
        with patch(
            "app.modules.hr.services.collaboration_service.StaffTaskResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.create_task(data, admin_user)
        self.session.commit.assert_awaited()


# =====================================================================
#  BiometricService
# =====================================================================


class TestBiometricService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.hr.services.biometric_service import BiometricService

        self.session = mock_session
        self.svc = BiometricService(mock_session)
        self.svc.repo = AsyncMock()

    # -- list_devices --------------------------------------------------

    async def test_list_devices_raises_permission_for_non_admin(self, staff_user):
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.list_devices(staff_user)

    async def test_list_devices_success(self, admin_user):
        devices = [make_biometric_device(id=i) for i in (1, 2)]
        self.svc.repo.list_devices = AsyncMock(return_value=devices)
        with patch(
            "app.modules.hr.services.biometric_service.BiometricDeviceResponse.model_validate",
            return_value=MagicMock(),
        ):
            result = await self.svc.list_devices(admin_user)
        assert len(result) == 2

    # -- create_device -------------------------------------------------

    async def test_create_device_raises_permission_for_non_admin(self, staff_user):
        data = MagicMock()
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.create_device(data, staff_user)

    async def test_create_device_success(self, admin_user):
        device = make_biometric_device()
        self.svc.repo.create_device = AsyncMock(return_value=device)
        data = MagicMock()
        data.model_dump.return_value = {"device_name": "Gate A"}
        with patch(
            "app.modules.hr.services.biometric_service.BiometricDeviceResponse.model_validate",
            return_value=MagicMock(),
        ):
            await self.svc.create_device(data, admin_user)
        self.session.commit.assert_awaited()

    # -- ingest_logs ---------------------------------------------------

    async def test_ingest_logs_returns_count(self, admin_user):
        device = make_biometric_device()
        self.svc.repo.get_device = AsyncMock(return_value=device)
        self.svc.repo.bulk_insert_logs = AsyncMock(return_value=10)
        self.svc.repo.update_last_sync = AsyncMock()
        data = MagicMock(device_id=1, logs=[MagicMock()])
        data.logs[0].model_dump.return_value = {"biometric_user_id": "u1"}
        result = await self.svc.ingest_logs(data, admin_user)
        assert result.logs_processed == 10
        self.session.commit.assert_awaited()
        self.svc.repo.update_last_sync.assert_awaited()

    async def test_ingest_logs_raises_permission_for_non_admin(self, staff_user):
        data = MagicMock()
        with pytest.raises(InsufficientPermissionsError):
            await self.svc.ingest_logs(data, staff_user)

    async def test_ingest_logs_raises_device_not_found(self, admin_user):
        self.svc.repo.get_device = AsyncMock(return_value=None)
        data = MagicMock(device_id=999, logs=[])
        with pytest.raises(ResourceNotFoundError):
            await self.svc.ingest_logs(data, admin_user)


# =====================================================================
#  Multi-Tenant Isolation Tests
# =====================================================================


class TestMultiTenantIsolation:
    """Verify school_id isolation at the service layer."""

    async def test_teacher_service_school_id_from_current_user(self, mock_session):
        from app.modules.hr.services.teacher_service import TeacherService

        svc = TeacherService(mock_session)
        svc.repo = AsyncMock()
        teacher = make_teacher()
        svc.repo.get_with_subjects = AsyncMock(return_value=teacher)
        user = make_user(school_id=42)
        with patch(
            "app.modules.hr.services.teacher_service.TeacherResponse.model_validate",
            return_value=MagicMock(),
        ):
            await svc.get_teacher(1, user)
        call_args = svc.repo.get_with_subjects.call_args[0]
        assert call_args[0] == 42

    async def test_leave_service_list_all_uses_current_user_school(self, mock_session):
        from app.modules.hr.services.leave_service import LeaveAndDevelopmentService

        svc = LeaveAndDevelopmentService(mock_session)
        svc.repo = AsyncMock()
        svc.repo.count_leaves = AsyncMock(return_value=0)
        svc.repo.list_leaves = AsyncMock(return_value=[])
        user = make_user(school_id=42, role="admin")
        with patch(
            "app.modules.hr.services.leave_service.StaffLeaveSummary.model_validate",
            return_value=MagicMock(),
        ):
            await svc.list_all_leaves(user)
        call_args = svc.repo.list_leaves.call_args[0]
        assert call_args[0] == 42

    async def test_attendance_check_in_uses_current_user_school(self, mock_session):
        from app.modules.hr.services.attendance_service import AttendanceService

        svc = AttendanceService(mock_session)
        svc.repo = AsyncMock()
        fresh = make_attendance(check_in_time=None)
        svc.repo.get_or_create_attendance = AsyncMock(return_value=(fresh, True))
        svc.repo.get_user_shift = AsyncMock(return_value=None)
        svc.repo.update_attendance = AsyncMock()
        svc.repo.get_attendance_by_date = AsyncMock(return_value=make_attendance())
        user = make_user(school_id=42)
        with patch(
            "app.modules.hr.services.attendance_service.StaffAttendanceResponse.model_validate",
            return_value=MagicMock(),
        ):
            await svc.check_in(user)
        call_args = svc.repo.get_or_create_attendance.call_args[0]
        assert call_args[0] == 42

    async def test_collaboration_toggle_like_uses_current_user_school(self, mock_session):
        from app.modules.hr.services.collaboration_service import CollaborationService

        svc = CollaborationService(mock_session)
        svc.repo = AsyncMock()
        post = make_wall_post()
        svc.repo.get_post = AsyncMock(return_value=post)
        svc.repo.toggle_like = AsyncMock(return_value=True)
        svc.repo.get_like_count = AsyncMock(return_value=1)
        user = make_user(school_id=42)
        await svc.toggle_like(1, user)
        call_args = svc.repo.toggle_like.call_args[0]
        assert call_args[0] == 42

    async def test_service_never_accepts_raw_school_id_param(self):
        """No public service method should have 'school_id' as a parameter."""
        from app.modules.hr.services.attendance_service import AttendanceService
        from app.modules.hr.services.biometric_service import BiometricService
        from app.modules.hr.services.collaboration_service import CollaborationService
        from app.modules.hr.services.leave_service import LeaveAndDevelopmentService
        from app.modules.hr.services.teacher_service import TeacherService

        service_classes = [
            TeacherService, AttendanceService, LeaveAndDevelopmentService,
            CollaborationService, BiometricService,
        ]
        for cls in service_classes:
            for name, method in inspect.getmembers(cls, predicate=inspect.isfunction):
                if name.startswith("_"):
                    continue
                sig = inspect.signature(method)
                assert "school_id" not in sig.parameters, (
                    f"{cls.__name__}.{name}() has school_id param — "
                    f"school_id must come from current_user"
                )


# =====================================================================
#  Transaction Contract Tests
# =====================================================================


class TestTransactionContract:
    """
    Mutating methods → commit MUST be called.
    Read-only methods → commit must NOT be called.
    """

    # --- helpers -------------------------------------------------------

    @staticmethod
    def _teacher_svc(session):
        from app.modules.hr.services.teacher_service import TeacherService

        svc = TeacherService(session)
        svc.repo = AsyncMock()
        return svc

    @staticmethod
    def _attendance_svc(session):
        from app.modules.hr.services.attendance_service import AttendanceService

        svc = AttendanceService(session)
        svc.repo = AsyncMock()
        return svc

    @staticmethod
    def _leave_svc(session):
        from app.modules.hr.services.leave_service import LeaveAndDevelopmentService

        svc = LeaveAndDevelopmentService(session)
        svc.repo = AsyncMock()
        return svc

    @staticmethod
    def _collab_svc(session):
        from app.modules.hr.services.collaboration_service import CollaborationService

        svc = CollaborationService(session)
        svc.repo = AsyncMock()
        return svc

    @staticmethod
    def _bio_svc(session):
        from app.modules.hr.services.biometric_service import BiometricService

        svc = BiometricService(session)
        svc.repo = AsyncMock()
        return svc

    # === MUTATING — commit MUST be called =============================

    async def test_create_teacher_commits(self, mock_session, admin_user):
        svc = self._teacher_svc(mock_session)
        svc.repo.exists_by = AsyncMock(return_value=False)
        svc.repo.create = AsyncMock(return_value=make_teacher())
        svc.repo.get_with_subjects = AsyncMock(return_value=make_teacher())
        data = MagicMock(); data.model_dump.return_value = {"user_id": uuid4()}
        with patch("app.modules.hr.services.teacher_service.TeacherResponse.model_validate", return_value=MagicMock()):
            await svc.create_teacher(data, admin_user)
        mock_session.commit.assert_awaited()

    async def test_update_teacher_commits(self, mock_session, admin_user):
        svc = self._teacher_svc(mock_session)
        teacher = make_teacher()
        svc.repo.get = AsyncMock(return_value=teacher)
        svc.repo.update = AsyncMock()
        svc.repo.get_with_subjects = AsyncMock(return_value=teacher)
        data = MagicMock(); data.model_dump.return_value = {"first_name": "X"}
        with patch("app.modules.hr.services.teacher_service.TeacherResponse.model_validate", return_value=MagicMock()):
            await svc.update_teacher(1, data, admin_user)
        mock_session.commit.assert_awaited()

    async def test_deactivate_teacher_commits(self, mock_session, admin_user):
        svc = self._teacher_svc(mock_session)
        svc.repo.get = AsyncMock(return_value=make_teacher(is_active=True))
        svc.repo.deactivate = AsyncMock(return_value=make_teacher(is_active=False))
        with patch("app.modules.hr.services.teacher_service.TeacherResponse.model_validate", return_value=MagicMock()):
            await svc.deactivate_teacher(1, admin_user)
        mock_session.commit.assert_awaited()

    async def test_reactivate_teacher_commits(self, mock_session, admin_user):
        svc = self._teacher_svc(mock_session)
        svc.repo.get = AsyncMock(return_value=make_teacher(is_active=False))
        svc.repo.reactivate = AsyncMock(return_value=make_teacher(is_active=True))
        with patch("app.modules.hr.services.teacher_service.TeacherResponse.model_validate", return_value=MagicMock()):
            await svc.reactivate_teacher(1, admin_user)
        mock_session.commit.assert_awaited()

    async def test_delete_teacher_commits(self, mock_session, admin_user):
        svc = self._teacher_svc(mock_session)
        svc.repo.get = AsyncMock(return_value=make_teacher())
        svc.repo.delete = AsyncMock()
        await svc.delete_teacher(1, admin_user)
        mock_session.commit.assert_awaited()

    async def test_assign_subject_commits(self, mock_session, admin_user):
        svc = self._teacher_svc(mock_session)
        svc.repo.get = AsyncMock(return_value=make_teacher())
        svc.repo.get_subjects = AsyncMock(return_value=[])
        svc.repo.assign_subject = AsyncMock(return_value=make_teacher_subject())
        data = MagicMock(subject_id=5, is_primary=False, proficiency_level="expert",
                         years_teaching_subject=3, certification_number=None)
        with patch("app.modules.hr.services.teacher_service.TeacherSubjectResponse.model_validate", return_value=MagicMock()):
            await svc.assign_subject(1, data, admin_user)
        mock_session.commit.assert_awaited()

    async def test_check_in_commits(self, mock_session, admin_user):
        svc = self._attendance_svc(mock_session)
        fresh = make_attendance(check_in_time=None)
        svc.repo.get_or_create_attendance = AsyncMock(return_value=(fresh, True))
        svc.repo.get_user_shift = AsyncMock(return_value=None)
        svc.repo.update_attendance = AsyncMock()
        svc.repo.get_attendance_by_date = AsyncMock(return_value=make_attendance())
        with patch("app.modules.hr.services.attendance_service.StaffAttendanceResponse.model_validate", return_value=MagicMock()):
            await svc.check_in(admin_user)
        mock_session.commit.assert_awaited()

    async def test_check_out_commits(self, mock_session, admin_user):
        svc = self._attendance_svc(mock_session)
        att = make_attendance(
            check_in_time=dt.datetime(2026, 2, 27, 8, 0, tzinfo=dt.timezone.utc),
            check_out_time=None,
        )
        svc.repo.get_attendance_by_date = AsyncMock(return_value=att)
        svc.repo.update_attendance = AsyncMock()
        svc.repo.get_user_shift = AsyncMock(return_value=None)
        checkout = dt.datetime(2026, 2, 27, 16, 0, tzinfo=dt.timezone.utc)
        with patch("app.modules.hr.services.attendance_service.StaffAttendanceResponse.model_validate", return_value=MagicMock()):
            await svc.check_out(admin_user, check_out_time=checkout)
        mock_session.commit.assert_awaited()

    async def test_mark_attendance_manual_commits(self, mock_session, admin_user):
        svc = self._attendance_svc(mock_session)
        att = make_attendance()
        svc.repo.get_or_create_attendance = AsyncMock(return_value=(att, True))
        svc.repo.update_attendance = AsyncMock()
        svc.repo.get_attendance_by_date = AsyncMock(return_value=att)
        data = MagicMock(user_id=uuid4(), attendance_date=dt.date.today(), status="present", remarks=None)
        with patch("app.modules.hr.services.attendance_service.StaffAttendanceResponse.model_validate", return_value=MagicMock()):
            await svc.mark_attendance_manual(data, admin_user)
        mock_session.commit.assert_awaited()

    async def test_apply_for_leave_commits(self, mock_session, admin_user):
        svc = self._leave_svc(mock_session)
        svc.repo.list_leaves = AsyncMock(return_value=[])
        svc.repo.create_leave = AsyncMock(return_value=make_leave())
        data = MagicMock(start_date=dt.date(2026, 3, 1), end_date=dt.date(2026, 3, 2),
                         leave_type="sick", reason=None)
        with patch("app.modules.hr.services.leave_service.StaffLeaveResponse.model_validate", return_value=MagicMock()):
            await svc.apply_for_leave(data, admin_user)
        mock_session.commit.assert_awaited()

    async def test_approve_leave_commits(self, mock_session, admin_user):
        svc = self._leave_svc(mock_session)
        svc.repo.get_leave = AsyncMock(return_value=make_leave(status="pending"))
        svc.repo.update_leave_status = AsyncMock(return_value=make_leave(status="approved"))
        data = MagicMock()
        with patch("app.modules.hr.services.leave_service.StaffLeaveResponse.model_validate", return_value=MagicMock()):
            await svc.approve_leave(1, data, admin_user)
        mock_session.commit.assert_awaited()

    async def test_reject_leave_commits(self, mock_session, admin_user):
        svc = self._leave_svc(mock_session)
        svc.repo.get_leave = AsyncMock(return_value=make_leave(status="pending"))
        svc.repo.update_leave_status = AsyncMock(return_value=make_leave(status="rejected"))
        data = MagicMock()
        with patch("app.modules.hr.services.leave_service.StaffLeaveResponse.model_validate", return_value=MagicMock()):
            await svc.reject_leave(1, data, admin_user)
        mock_session.commit.assert_awaited()

    async def test_cancel_leave_commits(self, mock_session, staff_user):
        svc = self._leave_svc(mock_session)
        leave = make_leave(user_id=UUID(staff_user["user_id"]), status="pending")
        svc.repo.get_leave = AsyncMock(return_value=leave)
        svc.repo.update_leave_status = AsyncMock(return_value=make_leave(status="cancelled"))
        with patch("app.modules.hr.services.leave_service.StaffLeaveResponse.model_validate", return_value=MagicMock()):
            await svc.cancel_leave(1, staff_user)
        mock_session.commit.assert_awaited()

    async def test_toggle_like_commits(self, mock_session, admin_user):
        svc = self._collab_svc(mock_session)
        svc.repo.get_post = AsyncMock(return_value=make_wall_post())
        svc.repo.toggle_like = AsyncMock(return_value=True)
        svc.repo.get_like_count = AsyncMock(return_value=1)
        await svc.toggle_like(1, admin_user)
        mock_session.commit.assert_awaited()

    async def test_create_task_commits(self, mock_session, admin_user):
        svc = self._collab_svc(mock_session)
        svc.repo.create_task = AsyncMock(return_value=make_task())
        data = MagicMock(title="T", description=None, assigned_to=uuid4(),
                         priority="medium", due_date=None, attachment_urls=None)
        with patch("app.modules.hr.services.collaboration_service.StaffTaskResponse.model_validate", return_value=MagicMock()):
            await svc.create_task(data, admin_user)
        mock_session.commit.assert_awaited()

    async def test_update_task_status_commits(self, mock_session, admin_user):
        svc = self._collab_svc(mock_session)
        task = make_task(status="assigned", assigned_to=admin_user["user_id"])
        svc.repo.get_task = AsyncMock(return_value=task)
        svc.repo.update_task_status = AsyncMock(return_value=make_task(status="in_progress"))
        data = MagicMock(status="in_progress")
        with patch("app.modules.hr.services.collaboration_service.StaffTaskResponse.model_validate", return_value=MagicMock()):
            await svc.update_task_status(1, data, admin_user)
        mock_session.commit.assert_awaited()

    async def test_assign_inventory_commits(self, mock_session, admin_user):
        svc = self._collab_svc(mock_session)
        svc.repo.create_inventory_assignment = AsyncMock(return_value=make_inventory_assignment())
        data = MagicMock(user_id=uuid4(), inventory_item_id=1,
                         inventory_serial_number="SN", assigned_date=None)
        with patch("app.modules.hr.services.collaboration_service.StaffInventoryAssignmentResponse.model_validate", return_value=MagicMock()):
            await svc.assign_inventory(data, admin_user)
        mock_session.commit.assert_awaited()

    async def test_return_inventory_commits(self, mock_session, admin_user):
        svc = self._collab_svc(mock_session)
        inv = make_inventory_assignment(status="assigned")
        updated = make_inventory_assignment(status="returned")
        svc.repo.update_inventory_assignment = AsyncMock(side_effect=[inv, updated])
        data = MagicMock(return_date=dt.date(2026, 2, 27))
        with patch("app.modules.hr.services.collaboration_service.StaffInventoryAssignmentResponse.model_validate", return_value=MagicMock()):
            await svc.return_inventory(1, data, admin_user)
        mock_session.commit.assert_awaited()

    # === READ-ONLY — commit must NOT be called ========================

    async def test_list_teachers_does_not_commit(self, mock_session, admin_user):
        svc = self._teacher_svc(mock_session)
        svc.repo.count = AsyncMock(return_value=0)
        svc.repo.list_active = AsyncMock(return_value=[])
        await svc.list_teachers(admin_user)
        mock_session.commit.assert_not_awaited()

    async def test_get_teacher_does_not_commit(self, mock_session, admin_user):
        svc = self._teacher_svc(mock_session)
        svc.repo.get_with_subjects = AsyncMock(return_value=make_teacher())
        with patch("app.modules.hr.services.teacher_service.TeacherResponse.model_validate", return_value=MagicMock()):
            await svc.get_teacher(1, admin_user)
        mock_session.commit.assert_not_awaited()

    async def test_list_shifts_does_not_commit(self, mock_session, admin_user):
        svc = self._attendance_svc(mock_session)
        svc.repo.list_shifts = AsyncMock(return_value=[])
        with patch("app.modules.hr.services.attendance_service.StaffShiftResponse.model_validate", return_value=MagicMock()):
            await svc.list_shifts(admin_user)
        mock_session.commit.assert_not_awaited()

    async def test_list_leaves_does_not_commit(self, mock_session, admin_user):
        svc = self._leave_svc(mock_session)
        svc.repo.count_leaves = AsyncMock(return_value=0)
        svc.repo.list_leaves = AsyncMock(return_value=[])
        with patch("app.modules.hr.services.leave_service.StaffLeaveSummary.model_validate", return_value=MagicMock()):
            await svc.list_all_leaves(admin_user)
        mock_session.commit.assert_not_awaited()

    async def test_list_posts_does_not_commit(self, mock_session, admin_user):
        svc = self._collab_svc(mock_session)
        svc.repo.list_posts = AsyncMock(return_value=[])
        await svc.list_posts(admin_user)
        mock_session.commit.assert_not_awaited()

    async def test_list_tasks_does_not_commit(self, mock_session, admin_user):
        svc = self._collab_svc(mock_session)
        svc.repo.count_tasks = AsyncMock(return_value=0)
        svc.repo.list_tasks = AsyncMock(return_value=[])
        with patch("app.modules.hr.services.collaboration_service.StaffTaskSummary.model_validate", return_value=MagicMock()):
            await svc.list_all_tasks(admin_user)
        mock_session.commit.assert_not_awaited()

    async def test_get_active_cycle_does_not_commit(self, mock_session, admin_user):
        svc = self._leave_svc(mock_session)
        cycle = make_feedback_cycle(is_active=True)
        svc.repo.get_active_cycle = AsyncMock(return_value=cycle)
        with patch("app.modules.hr.services.leave_service.FeedbackCycleResponse.model_validate", return_value=MagicMock()):
            await svc.get_active_feedback_cycle(admin_user)
        mock_session.commit.assert_not_awaited()
