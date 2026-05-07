"""Tests for PucScheduleService and PucSessionGenerationService.

Covers: schedule CRUD with conflict detection, session generation (idempotency,
date-range validation, span guard), session cancellation, and get_sessions.
"""

from __future__ import annotations

import datetime as dt
import pytest
from unittest.mock import AsyncMock

from app.core.exceptions import InvalidDataError, ResourceNotFoundError
from app.modules.puc.services.schedule_service import (
    PucScheduleService,
    PucSessionGenerationService,
)
from app.modules.puc.schemas.schedule import ScheduleCreate, ScheduleUpdate

from .conftest import (
    SCHOOL_ID,
    ACADEMIC_YEAR_ID,
    ACTOR_ID,
    make_offering,
    make_schedule,
    make_session,
    _Attr,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_schedule_svc(mock_session) -> PucScheduleService:
    svc = PucScheduleService(mock_session)
    svc.schedule_repo = AsyncMock()
    svc.offering_repo = AsyncMock()
    return svc


def _make_session_svc(mock_session) -> PucSessionGenerationService:
    svc = PucSessionGenerationService(mock_session)
    svc.schedule_repo = AsyncMock()
    svc.session_repo = AsyncMock()
    svc.offering_repo = AsyncMock()
    return svc


def _schedule_create(period_number: int = 1, room_number: str = "R101") -> ScheduleCreate:
    return ScheduleCreate(
        academic_year_id=ACADEMIC_YEAR_ID,
        offering_id=1,
        day_of_week=0,  # Monday
        period_number=period_number,
        room_number=room_number,
    )


# ---------------------------------------------------------------------------
# TestPucScheduleService
# ---------------------------------------------------------------------------

class TestPucScheduleService:

    # -----------------------------------------------------------------------
    # create_schedule
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_create_schedule_success_period_based(self, mock_session):
        svc = _make_schedule_svc(mock_session)
        offering = make_offering(id=1, teacher_id=10, is_active=True)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)
        svc.schedule_repo.get_schedules_for_conflict_check = AsyncMock(return_value=[])
        schedule = make_schedule(id=1)
        svc.schedule_repo.create = AsyncMock(return_value=schedule)

        result = await svc.create_schedule(
            school_id=SCHOOL_ID,
            payload=_schedule_create(period_number=1),
            actor_id=ACTOR_ID,
        )

        assert result.id == 1
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_schedule_success_time_based(self, mock_session):
        svc = _make_schedule_svc(mock_session)
        offering = make_offering(id=1, teacher_id=10, is_active=True)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)
        # period_number=0 sentinel → _detect_conflicts returns [] without calling repo
        svc.schedule_repo.get_schedules_for_conflict_check = AsyncMock(return_value=[])
        schedule = make_schedule(id=2, period_number=0)
        svc.schedule_repo.create = AsyncMock(return_value=schedule)

        # Time-based schedule: no period_number, supply start_time and end_time
        payload = ScheduleCreate(
            academic_year_id=ACADEMIC_YEAR_ID,
            offering_id=1,
            day_of_week=0,
            start_time=dt.time(9, 0),
            end_time=dt.time(9, 45),
        )

        result = await svc.create_schedule(
            school_id=SCHOOL_ID,
            payload=payload,
            actor_id=ACTOR_ID,
        )

        assert result.id == 2
        # Conflict check repo should NOT have been called because period=0
        svc.schedule_repo.get_schedules_for_conflict_check.assert_not_called()
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_schedule_teacher_conflict_raises(self, mock_session):
        svc = _make_schedule_svc(mock_session)
        offering = make_offering(id=1, teacher_id=10, is_active=True)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)

        conflict_schedule = make_schedule(id=2, offering_id=2, room_number="R999")
        conflict_schedule.offering = _Attr(teacher_id=10, room_number="R999")
        svc.schedule_repo.get_schedules_for_conflict_check = AsyncMock(
            return_value=[conflict_schedule]
        )

        with pytest.raises(InvalidDataError) as exc_info:
            await svc.create_schedule(
                school_id=SCHOOL_ID,
                payload=_schedule_create(period_number=1),
                actor_id=ACTOR_ID,
            )

        assert "conflict" in exc_info.value.message.lower()
        mock_session.rollback.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_schedule_room_conflict_raises(self, mock_session):
        svc = _make_schedule_svc(mock_session)
        offering = make_offering(id=1, teacher_id=10, is_active=True)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)

        # Different teacher but same room_number → room conflict
        conflict_schedule = make_schedule(id=2, offering_id=2, room_number="R101")
        conflict_schedule.offering = _Attr(teacher_id=99, room_number="R101")
        svc.schedule_repo.get_schedules_for_conflict_check = AsyncMock(
            return_value=[conflict_schedule]
        )

        with pytest.raises(InvalidDataError) as exc_info:
            await svc.create_schedule(
                school_id=SCHOOL_ID,
                payload=_schedule_create(period_number=1, room_number="R101"),
                actor_id=ACTOR_ID,
            )

        assert "conflict" in exc_info.value.message.lower()
        mock_session.rollback.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_schedule_offering_not_found_raises(self, mock_session):
        svc = _make_schedule_svc(mock_session)
        svc.offering_repo.get_by_id = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.create_schedule(
                school_id=SCHOOL_ID,
                payload=_schedule_create(),
                actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_called_once()

    @pytest.mark.asyncio
    async def test_create_schedule_offering_inactive_raises(self, mock_session):
        svc = _make_schedule_svc(mock_session)
        offering = make_offering(id=1, is_active=False)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)

        with pytest.raises(InvalidDataError) as exc_info:
            await svc.create_schedule(
                school_id=SCHOOL_ID,
                payload=_schedule_create(),
                actor_id=ACTOR_ID,
            )

        assert "inactive" in exc_info.value.message.lower()
        mock_session.rollback.assert_called_once()

    # -----------------------------------------------------------------------
    # get_schedule
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_schedule_success(self, mock_session):
        svc = _make_schedule_svc(mock_session)
        svc.schedule_repo.get_by_id = AsyncMock(return_value=make_schedule(id=1))

        result = await svc.get_schedule(school_id=SCHOOL_ID, schedule_id=1)

        assert result.id == 1

    @pytest.mark.asyncio
    async def test_get_schedule_not_found_raises(self, mock_session):
        svc = _make_schedule_svc(mock_session)
        svc.schedule_repo.get_by_id = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.get_schedule(school_id=SCHOOL_ID, schedule_id=999)

    # -----------------------------------------------------------------------
    # list_schedules
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_list_schedules_with_filters(self, mock_session):
        svc = _make_schedule_svc(mock_session)
        svc.schedule_repo.list = AsyncMock(return_value=[make_schedule(id=1)])

        result = await svc.list_schedules(
            school_id=SCHOOL_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
        )

        assert len(result) == 1
        call_kwargs = svc.schedule_repo.list.call_args
        filters = call_kwargs.kwargs.get("filters") or call_kwargs.args[1]
        assert filters.get("academic_year_id") == ACADEMIC_YEAR_ID

    # -----------------------------------------------------------------------
    # update_schedule
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_update_schedule_success(self, mock_session):
        svc = _make_schedule_svc(mock_session)
        schedule = make_schedule(id=1, period_number=1, offering_id=1)
        updated_schedule = make_schedule(id=1, period_number=2)
        # First call returns schedule; conflict check; after update, get_schedule calls get_by_id again
        svc.schedule_repo.get_by_id = AsyncMock(
            side_effect=[schedule, updated_schedule]
        )
        offering = make_offering(id=1, teacher_id=10, is_active=True)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)
        svc.schedule_repo.get_schedules_for_conflict_check = AsyncMock(return_value=[])
        svc.schedule_repo.update = AsyncMock()

        payload = ScheduleUpdate(period_number=2)
        result = await svc.update_schedule(
            school_id=SCHOOL_ID,
            schedule_id=1,
            payload=payload,
            actor_id=ACTOR_ID,
        )

        svc.schedule_repo.update.assert_called_once()
        mock_session.commit.assert_called_once()
        assert result.id == 1

    @pytest.mark.asyncio
    async def test_update_schedule_both_times_required(self, mock_session):
        svc = _make_schedule_svc(mock_session)
        # Schedule currently has period_number=1 and no times
        schedule = make_schedule(
            id=1,
            period_number=1,
            start_time=None,
            end_time=None,
            offering_id=1,
        )
        svc.schedule_repo.get_by_id = AsyncMock(return_value=schedule)
        offering = make_offering(id=1, teacher_id=10, is_active=True)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)

        # Payload sets period_number=None (sentinel 0 after normalisation) and
        # only start_time, making end_time missing → mismatch error
        payload = ScheduleUpdate(period_number=None, start_time=dt.time(9, 0))

        with pytest.raises(InvalidDataError) as exc_info:
            await svc.update_schedule(
                school_id=SCHOOL_ID,
                schedule_id=1,
                payload=payload,
                actor_id=ACTOR_ID,
            )

        assert "start_time" in exc_info.value.message.lower() or "end_time" in exc_info.value.message.lower()
        mock_session.rollback.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_schedule_no_period_no_time_raises(self, mock_session):
        svc = _make_schedule_svc(mock_session)
        # Schedule currently has period_number=1, no times
        schedule = make_schedule(
            id=1,
            period_number=1,
            start_time=None,
            end_time=None,
            offering_id=1,
        )
        svc.schedule_repo.get_by_id = AsyncMock(return_value=schedule)
        offering = make_offering(id=1, teacher_id=10, is_active=True)
        svc.offering_repo.get_by_id = AsyncMock(return_value=offering)

        # Setting period_number=None and not providing times → period=0, no times → error
        payload = ScheduleUpdate(period_number=None)

        with pytest.raises(InvalidDataError):
            await svc.update_schedule(
                school_id=SCHOOL_ID,
                schedule_id=1,
                payload=payload,
                actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_called_once()

    @pytest.mark.asyncio
    async def test_update_schedule_not_found_raises(self, mock_session):
        svc = _make_schedule_svc(mock_session)
        svc.schedule_repo.get_by_id = AsyncMock(return_value=None)

        payload = ScheduleUpdate(period_number=2)
        with pytest.raises(ResourceNotFoundError):
            await svc.update_schedule(
                school_id=SCHOOL_ID,
                schedule_id=999,
                payload=payload,
                actor_id=ACTOR_ID,
            )

    # -----------------------------------------------------------------------
    # delete_schedule
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_delete_schedule_success(self, mock_session):
        svc = _make_schedule_svc(mock_session)
        svc.schedule_repo.get_by_id = AsyncMock(return_value=make_schedule(id=1))
        svc.schedule_repo.delete = AsyncMock()

        result = await svc.delete_schedule(
            school_id=SCHOOL_ID,
            schedule_id=1,
            actor_id=ACTOR_ID,
        )

        assert result is True
        svc.schedule_repo.delete.assert_called_once()
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_delete_schedule_not_found_raises(self, mock_session):
        svc = _make_schedule_svc(mock_session)
        svc.schedule_repo.get_by_id = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.delete_schedule(
                school_id=SCHOOL_ID,
                schedule_id=999,
                actor_id=ACTOR_ID,
            )


# ---------------------------------------------------------------------------
# TestPucSessionGenerationService
# ---------------------------------------------------------------------------

class TestPucSessionGenerationService:

    # -----------------------------------------------------------------------
    # generate_sessions
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_generate_sessions_creates_new(self, mock_session):
        svc = _make_session_svc(mock_session)

        # 2026-01-05 is a Monday
        start_date = dt.date(2026, 1, 5)
        end_date = dt.date(2026, 1, 5)

        monday_schedule = make_schedule(
            id=1,
            offering_id=1,
            day_of_week=0,
            period_number=1,
        )
        svc.schedule_repo.list = AsyncMock(return_value=[monday_schedule])
        svc.offering_repo.get_by_id = AsyncMock(
            return_value=make_offering(id=1, offering_type="theory")
        )
        svc.session_repo.get_existing_session_keys = AsyncMock(return_value=set())
        svc.session_repo.bulk_create_sessions = AsyncMock()

        result = await svc.generate_sessions(
            school_id=SCHOOL_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            start_date=start_date,
            end_date=end_date,
        )

        assert result.created_count == 1
        svc.session_repo.bulk_create_sessions.assert_called_once()
        mock_session.commit.assert_called_once()

    @pytest.mark.asyncio
    async def test_generate_sessions_idempotent_all_existing(self, mock_session):
        svc = _make_session_svc(mock_session)

        # 2026-01-05 is a Monday
        start_date = dt.date(2026, 1, 5)
        end_date = dt.date(2026, 1, 5)
        monday_date = dt.date(2026, 1, 5)

        monday_schedule = make_schedule(
            id=1,
            offering_id=1,
            day_of_week=0,
            period_number=1,
        )
        svc.schedule_repo.list = AsyncMock(return_value=[monday_schedule])
        svc.offering_repo.get_by_id = AsyncMock(
            return_value=make_offering(id=1, offering_type="theory")
        )
        # The key for this session already exists → skipped
        existing_key = (1, monday_date, 1)
        svc.session_repo.get_existing_session_keys = AsyncMock(
            return_value={existing_key}
        )
        svc.session_repo.bulk_create_sessions = AsyncMock()

        result = await svc.generate_sessions(
            school_id=SCHOOL_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            start_date=start_date,
            end_date=end_date,
        )

        assert result.skipped_count == 1
        assert result.created_count == 0
        svc.session_repo.bulk_create_sessions.assert_not_called()
        mock_session.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_generate_sessions_no_schedules_returns_empty(self, mock_session):
        svc = _make_session_svc(mock_session)
        svc.schedule_repo.list = AsyncMock(return_value=[])

        result = await svc.generate_sessions(
            school_id=SCHOOL_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            start_date=dt.date(2026, 1, 5),
            end_date=dt.date(2026, 1, 9),
        )

        assert result.created_count == 0
        mock_session.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_generate_sessions_date_range_invalid_raises(self, mock_session):
        svc = _make_session_svc(mock_session)

        with pytest.raises(InvalidDataError) as exc_info:
            await svc.generate_sessions(
                school_id=SCHOOL_ID,
                academic_year_id=ACADEMIC_YEAR_ID,
                start_date=dt.date(2026, 1, 10),
                end_date=dt.date(2026, 1, 5),  # end before start
            )

        assert "start_date" in exc_info.value.message.lower()

    @pytest.mark.asyncio
    async def test_generate_sessions_span_exceeded_raises(self, mock_session):
        svc = _make_session_svc(mock_session)

        with pytest.raises(InvalidDataError) as exc_info:
            await svc.generate_sessions(
                school_id=SCHOOL_ID,
                academic_year_id=ACADEMIC_YEAR_ID,
                start_date=dt.date(2026, 1, 1),
                end_date=dt.date(2026, 7, 31),  # 211 days > 180
            )

        assert "180" in exc_info.value.message

    # -----------------------------------------------------------------------
    # cancel_session
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_cancel_session_success(self, mock_session):
        svc = _make_session_svc(mock_session)
        session_obj = make_session(id=1, is_cancelled=False)
        cancelled_session = make_session(id=1, is_cancelled=True)
        svc.session_repo.get_by_id = AsyncMock(
            side_effect=[session_obj, cancelled_session]
        )
        svc.session_repo.update = AsyncMock()

        result = await svc.cancel_session(
            school_id=SCHOOL_ID,
            session_id=1,
            actor_id=ACTOR_ID,
        )

        svc.session_repo.update.assert_called_once()
        mock_session.commit.assert_called_once()
        assert result.is_cancelled is True

    @pytest.mark.asyncio
    async def test_cancel_session_already_cancelled_idempotent(self, mock_session):
        svc = _make_session_svc(mock_session)
        session_obj = make_session(id=1, is_cancelled=True)
        svc.session_repo.get_by_id = AsyncMock(return_value=session_obj)

        result = await svc.cancel_session(
            school_id=SCHOOL_ID,
            session_id=1,
            actor_id=ACTOR_ID,
        )

        assert result.is_cancelled is True
        svc.session_repo.update.assert_not_called()
        mock_session.commit.assert_not_called()

    @pytest.mark.asyncio
    async def test_cancel_session_not_found_raises(self, mock_session):
        svc = _make_session_svc(mock_session)
        svc.session_repo.get_by_id = AsyncMock(return_value=None)

        with pytest.raises(ResourceNotFoundError):
            await svc.cancel_session(
                school_id=SCHOOL_ID,
                session_id=999,
                actor_id=ACTOR_ID,
            )

    # -----------------------------------------------------------------------
    # get_sessions
    # -----------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_get_sessions_returns_list(self, mock_session):
        svc = _make_session_svc(mock_session)
        svc.session_repo.get_sessions_by_offering = AsyncMock(
            return_value=[make_session(id=1)]
        )

        result = await svc.get_sessions(school_id=SCHOOL_ID, offering_id=1)

        assert len(result) == 1
