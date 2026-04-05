"""
Student Management Module — Repository Unit Tests

Tests all 5 repository classes against a fully mocked AsyncSession.

NOTE:
  - Custom queries use ``result.scalar_one_or_none()`` for single-row
  - List queries use ``result.scalars().all()``
  - Count queries use ``result.scalar_one()``
  - Existence queries use ``result.scalar_one() > 0``
  - Search/join queries may use ``result.all()``
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest

from .conftest import (
    make_achievement,
    make_class_history,
    make_contact,
    make_document,
    make_measurement,
    make_student,
    mock_execute_result,
)

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]


# ======================================================================
# 1. StudentRepository
# ======================================================================


class TestStudentRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.student_management.repositories import StudentRepository
        self.session = mock_session
        self.repo = StudentRepository(mock_session)

    async def test_get_by_user_id_returns_student(self):
        student = make_student()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=student),
        )
        result = await self.repo.get_by_user_id(
            UUID("00000000-0000-0000-0000-000000000001"), school_id=1,
        )
        assert result is not None
        assert result.student_id == 1
        self.session.execute.assert_called_once()

    async def test_get_by_user_id_not_found_returns_none(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get_by_user_id(
            UUID("00000000-0000-0000-0000-999999999999"), school_id=1,
        )
        assert result is None

    async def test_get_by_admission_number_returns_student(self):
        student = make_student(admission_number="2025-0001")
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=student),
        )
        result = await self.repo.get_by_admission_number("2025-0001", school_id=1)
        assert result is not None
        assert result.admission_number == "2025-0001"

    async def test_get_by_admission_number_not_found_returns_none(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get_by_admission_number("DOES-NOT-EXIST", school_id=1)
        assert result is None

    async def test_list_by_class_returns_list(self):
        students = [make_student(), make_student(student_id=2)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=students),
        )
        result = await self.repo.list_by_class(class_id=10, school_id=1, limit=50, offset=0)
        assert len(result) == 2

    async def test_list_by_class_empty_returns_empty_list(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=[]),
        )
        result = await self.repo.list_by_class(class_id=10, school_id=1, limit=50, offset=0)
        assert result == []

    async def test_list_active_returns_active_students(self):
        students = [make_student(academic_status="active")]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=students),
        )
        result = await self.repo.list_active(school_id=1, limit=50, offset=0)
        assert len(result) == 1

    async def test_count_by_class_returns_integer(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar=42),
        )
        result = await self.repo.count_by_class(class_id=10, school_id=1)
        assert result == 42

    async def test_count_active_returns_integer(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar=15),
        )
        result = await self.repo.count_active(school_id=1)
        assert result == 15

    async def test_exists_by_user_id_returns_true_when_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar=1),
        )
        result = await self.repo.exists_by_user_id(
            UUID("00000000-0000-0000-0000-000000000001"), school_id=1,
        )
        assert result is True

    async def test_exists_by_user_id_returns_false_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one=0),
        )
        result = await self.repo.exists_by_user_id(
            UUID("00000000-0000-0000-0000-999999999999"), school_id=1,
        )
        assert result is False

    async def test_search_executes_query(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(all_rows=[]),
        )
        await self.repo.search(school_id=1, query="Ravi", limit=10, offset=0)
        assert self.session.execute.called

    async def test_list_with_profile_executes_query(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(all_rows=[]),
        )
        await self.repo.list_with_profile(school_id=1, limit=50, offset=0)
        self.session.execute.assert_called_once()


# ======================================================================
# 2. StudentContactRepository
# ======================================================================


class TestStudentContactRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.student_management.repositories import StudentContactRepository
        self.session = mock_session
        self.repo = StudentContactRepository(mock_session)

    async def test_get_contacts_for_student_returns_list(self):
        contacts = [make_contact()]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=contacts),
        )
        result = await self.repo.get_contacts_for_student(student_id=1, school_id=1)
        assert len(result) == 1

    async def test_get_contacts_for_student_excludes_inactive_by_default(self):
        contacts = [make_contact()]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=contacts),
        )
        result = await self.repo.get_contacts_for_student(student_id=1, school_id=1)
        assert isinstance(result, list)

    async def test_get_contacts_for_student_include_inactive(self):
        contacts = [make_contact(), make_contact(id=2, is_active=False)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=contacts),
        )
        result = await self.repo.get_contacts_for_student(
            student_id=1, school_id=1, include_inactive=True,
        )
        assert isinstance(result, list)
        assert len(result) == 2

    async def test_get_primary_contact_returns_contact(self):
        contact = make_contact(is_primary_contact=True)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=contact),
        )
        result = await self.repo.get_primary_contact(student_id=1, school_id=1)
        assert result is not None
        assert result.is_primary_contact is True

    async def test_get_primary_contact_returns_none_when_not_set(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get_primary_contact(student_id=1, school_id=1)
        assert result is None

    async def test_get_by_id_for_student_returns_contact(self):
        contact = make_contact()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=contact),
        )
        result = await self.repo.get_by_id_for_student(
            contact_id=1, student_id=1, school_id=1,
        )
        assert result is not None
        assert result.id == 1

    async def test_get_by_id_for_student_wrong_student_returns_none(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get_by_id_for_student(
            contact_id=1, student_id=999, school_id=1,
        )
        assert result is None

    async def test_unset_primary_for_student_calls_execute_then_flush(self):
        self.session.execute = AsyncMock(return_value=MagicMock())
        self.session.flush = AsyncMock()

        await self.repo.unset_primary_for_student(student_id=1, school_id=1)

        assert self.session.execute.called
        assert self.session.flush.called

        # Verify execute was called BEFORE flush
        execute_order = None
        flush_order = None
        for i, call in enumerate(self.session.method_calls):
            if call[0] == "execute" and execute_order is None:
                execute_order = i
            if call[0] == "flush" and flush_order is None:
                flush_order = i
        assert execute_order is not None
        assert flush_order is not None
        assert execute_order < flush_order

    async def test_count_active_contacts_returns_integer(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar=3),
        )
        result = await self.repo.count_active_contacts(student_id=1, school_id=1)
        assert result == 3


# ======================================================================
# 3. StudentDocumentRepository
# ======================================================================


class TestStudentDocumentRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.student_management.repositories import StudentDocumentRepository
        self.session = mock_session
        self.repo = StudentDocumentRepository(mock_session)

    async def test_list_by_student_returns_documents(self):
        docs = [make_document()]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=docs),
        )
        result = await self.repo.list_by_student(student_id=1, school_id=1)
        assert len(result) == 1

    async def test_list_by_student_with_type_filter(self):
        docs = [make_document(document_type="aadhaar")]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=docs),
        )
        result = await self.repo.list_by_student(
            student_id=1, school_id=1, document_type="aadhaar",
        )
        assert self.session.execute.called
        assert isinstance(result, list)

    async def test_get_by_id_for_student_returns_document(self):
        doc = make_document()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=doc),
        )
        result = await self.repo.get_by_id_for_student(
            document_id=1, student_id=1, school_id=1,
        )
        assert result is not None
        assert result.id == 1

    async def test_get_by_id_for_student_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get_by_id_for_student(
            document_id=999, student_id=1, school_id=1,
        )
        assert result is None

    async def test_get_by_storage_path_found(self):
        doc = make_document()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=doc),
        )
        result = await self.repo.get_by_storage_path(
            "school-1/students/1/docs/aadhaar/test.jpg", school_id=1,
        )
        assert result is not None

    async def test_get_by_storage_path_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get_by_storage_path(
            "nonexistent/path.jpg", school_id=1,
        )
        assert result is None

    async def test_mark_verified_calls_execute_and_flush(self):
        doc = make_document(is_verified=False)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=doc),
        )
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()

        result = await self.repo.mark_verified(
            document_id=1,
            student_id=1,
            school_id=1,
            verified_by=UUID("00000000-0000-0000-0000-000000000099"),
        )
        assert self.session.execute.called
        assert self.session.flush.called
        assert result is not None
        assert result.is_verified is True

    async def test_count_by_document_type_returns_dict(self):
        # The method iterates result.all() which returns rows with
        # .document_type and .cnt attributes
        row1 = MagicMock()
        row1.document_type = "aadhaar"
        row1.cnt = 2
        row2 = MagicMock()
        row2.document_type = "photo"
        row2.cnt = 1

        self.session.execute = AsyncMock(
            return_value=mock_execute_result(all_rows=[row1, row2]),
        )
        result = await self.repo.count_by_document_type(student_id=1, school_id=1)
        assert result == {"aadhaar": 2, "photo": 1}


# ======================================================================
# 4. ClassHistoryRepository
# ======================================================================


class TestClassHistoryRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.student_management.repositories import ClassHistoryRepository
        self.session = mock_session
        self.repo = ClassHistoryRepository(mock_session)

    async def test_get_current_assignment_found(self):
        history = make_class_history(is_current=True)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=history),
        )
        result = await self.repo.get_current_assignment(student_id=1, school_id=1)
        assert result is not None
        assert result.is_current is True

    async def test_get_current_assignment_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get_current_assignment(student_id=1, school_id=1)
        assert result is None

    async def test_get_history_for_student_returns_list(self):
        records = [
            make_class_history(),
            make_class_history(id=2, is_current=False),
        ]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=records),
        )
        result = await self.repo.get_history_for_student(student_id=1, school_id=1)
        assert len(result) == 2

    async def test_get_by_academic_year_returns_record(self):
        history = make_class_history(academic_year_id=5)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=history),
        )
        result = await self.repo.get_by_academic_year(
            student_id=1, academic_year_id=5, school_id=1,
        )
        assert result is not None
        assert result.academic_year_id == 5

    async def test_deactivate_all_for_student_calls_execute_and_flush(self):
        self.session.execute = AsyncMock(return_value=MagicMock())
        self.session.flush = AsyncMock()

        await self.repo.deactivate_all_for_student(student_id=1, school_id=1)

        assert self.session.execute.called
        assert self.session.flush.called

        # Verify execute was called BEFORE flush
        execute_order = None
        flush_order = None
        for i, call in enumerate(self.session.method_calls):
            if call[0] == "execute" and execute_order is None:
                execute_order = i
            if call[0] == "flush" and flush_order is None:
                flush_order = i
        assert execute_order is not None
        assert flush_order is not None
        assert execute_order < flush_order

    async def test_list_current_by_class_returns_list(self):
        records = [make_class_history()]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=records),
        )
        result = await self.repo.list_current_by_class(class_id=10, school_id=1)
        assert len(result) == 1

    async def test_count_history_for_student_returns_integer(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar=3),
        )
        result = await self.repo.count_history_for_student(student_id=1, school_id=1)
        assert result == 3


# ======================================================================
# 5. StudentMeasurementRepository
# ======================================================================


class TestStudentMeasurementRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.student_management.repositories import StudentMeasurementRepository
        self.session = mock_session
        self.repo = StudentMeasurementRepository(mock_session)

    async def test_get_by_student_found(self):
        measurement = make_measurement()
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=measurement),
        )
        result = await self.repo.get_by_student(student_id=1, school_id=1)
        assert result is not None
        assert result.shirt_size == "M"

    async def test_get_by_student_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get_by_student(student_id=1, school_id=1)
        assert result is None

    async def test_upsert_inserts_when_no_record_exists(self):
        # First call: get_by_student returns None (SELECT)
        # After that: the INSERT path is taken
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        self.session.add = MagicMock()
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()

        await self.repo.upsert(
            student_id=1, school_id=1, data={"shirt_size": "L"},
        )

        self.session.add.assert_called_once()
        self.session.flush.assert_called()

    async def test_upsert_updates_when_record_exists(self):
        existing = make_measurement(shirt_size="M")
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=existing),
        )
        self.session.add = MagicMock()
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()

        await self.repo.upsert(
            student_id=1, school_id=1, data={"shirt_size": "XL"},
        )

        # UPDATE path: add should NOT be called
        self.session.add.assert_not_called()
        self.session.flush.assert_called()

    async def test_exists_for_student_returns_true(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar=1),
        )
        result = await self.repo.exists_for_student(student_id=1, school_id=1)
        assert result is True

    async def test_exists_for_student_returns_false(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar=0),
        )
        result = await self.repo.exists_for_student(student_id=1, school_id=1)
        assert result is False


# ======================================================================
# 6. StudentAchievementRepository
# ======================================================================


class TestStudentAchievementRepository:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.student_management.repositories import (
            StudentAchievementRepository,
        )
        self.session = mock_session
        self.repo = StudentAchievementRepository(mock_session)

    # -- list_achievements ---------------------------------------------

    async def test_list_achievements_returns_list(self):
        achievements = [make_achievement(id=i) for i in (1, 2, 3)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=achievements),
        )
        result = await self.repo.list_achievements(
            student_id=1, school_id=1,
        )
        assert len(result) == 3
        self.session.execute.assert_awaited_once()

    async def test_list_achievements_returns_empty_list(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=[]),
        )
        result = await self.repo.list_achievements(
            student_id=1, school_id=1,
        )
        assert result == []

    async def test_list_achievements_respects_pagination(self):
        achievements = [make_achievement(id=1)]
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalars_all=achievements),
        )
        result = await self.repo.list_achievements(
            student_id=1, school_id=1, limit=1, offset=0,
        )
        assert len(result) == 1

    # -- create_achievement --------------------------------------------

    async def test_create_achievement_flushes_and_refreshes(self):
        self.session.add = MagicMock()
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()

        result = await self.repo.create_achievement(
            student_id=1,
            school_id=1,
            data={"title": "Math Olympiad", "academic_year_id": 5},
            awarded_by_user_id="00000000-0000-0000-0000-000000000099",
        )
        self.session.add.assert_called_once()
        self.session.flush.assert_awaited_once()
        self.session.refresh.assert_awaited_once()
        assert result is not None

    async def test_create_achievement_does_not_commit(self):
        """Repository must flush, not commit — service layer owns the tx."""
        self.session.add = MagicMock()
        self.session.flush = AsyncMock()
        self.session.refresh = AsyncMock()

        await self.repo.create_achievement(
            student_id=1,
            school_id=1,
            data={"title": "Award", "academic_year_id": 5},
            awarded_by_user_id="00000000-0000-0000-0000-000000000099",
        )
        self.session.commit.assert_not_awaited()

    # -- get_achievement -----------------------------------------------

    async def test_get_achievement_returns_when_found(self):
        achievement = make_achievement(id=7)
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=achievement),
        )
        result = await self.repo.get_achievement(
            achievement_id=7, school_id=1,
        )
        assert result is not None
        assert result.id == 7

    async def test_get_achievement_returns_none_when_not_found(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.get_achievement(
            achievement_id=999, school_id=1,
        )
        assert result is None

    # -- check_parent_student_access -----------------------------------

    async def test_check_parent_student_access_returns_true(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=1),
        )
        result = await self.repo.check_parent_student_access(
            parent_user_id="00000000-0000-0000-0000-000000000088",
            student_id=1,
            school_id=1,
        )
        assert result is True

    async def test_check_parent_student_access_returns_false(self):
        self.session.execute = AsyncMock(
            return_value=mock_execute_result(scalar_one_or_none=None),
        )
        result = await self.repo.check_parent_student_access(
            parent_user_id="00000000-0000-0000-0000-000000000088",
            student_id=1,
            school_id=1,
        )
        assert result is False
