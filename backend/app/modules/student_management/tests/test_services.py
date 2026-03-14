"""
Student Management Module — Service Unit Tests

Tests all 6 service classes (StudentReportingService excluded — read-only
reporting, no business logic warranting unit coverage).

Pattern:
  - Construct service with a real ``mock_session``.
  - Replace internally-built repos with ``AsyncMock`` instances
    (Pattern B — post-construction attribute assignment).
  - Assert repo calls, audit writes, commits, rollbacks, and exceptions.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock
from uuid import UUID

import pytest

from app.core.exceptions import (
    DuplicateResourceError,
    InvalidDataError,
    ResourceNotFoundError,
    StudentNotFoundError,
)

from .conftest import (
    make_achievement,
    make_class_history,
    make_contact,
    make_document,
    make_measurement,
    make_student,
)

pytestmark = [pytest.mark.unit, pytest.mark.asyncio]


# ── helpers ──────────────────────────────────────────────────────────────────

def _user(
    school_id: int = 1,
    user_id: str = "00000000-0000-0000-0000-000000000099",
    role: str = "admin",
    email: str = "admin@testschool.com",
) -> dict:
    return {
        "school_id": school_id,
        "user_id": user_id,
        "role": role,
        "email": email,
    }


# ======================================================================
# 1. StudentService
# ======================================================================


class TestStudentService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.student_management.services.student_service import (
            StudentService,
        )

        self.session = mock_session
        self.svc = StudentService(mock_session)

        # Replace repos with mocks (Pattern B)
        self.svc.student_repo = AsyncMock()
        self.svc.contact_repo = AsyncMock()
        self.svc.document_repo = AsyncMock()
        self.svc.history_repo = AsyncMock()
        self.svc.measurement_repo = AsyncMock()
        self.svc.achievement_repo = AsyncMock()
        self.svc.audit_repo = AsyncMock()

    # ── enroll_student ───────────────────────────────────────────────

    async def test_enroll_student_happy_path(self):
        from app.modules.student_management.schemas import StudentCreate

        student = make_student()
        self.svc.student_repo.exists_by_user_id = AsyncMock(return_value=False)
        self.svc.student_repo.get_by_admission_number = AsyncMock(return_value=None)
        self.svc.student_repo.create = AsyncMock(return_value=student)

        data = StudentCreate(
            user_id=UUID("00000000-0000-0000-0000-000000000001"),
            admission_number="2026-0001",
        )
        result = await self.svc.enroll_student(data, _user())

        self.svc.student_repo.create.assert_called_once()
        self.svc.audit_repo.log_action.assert_called_once()
        self.session.commit.assert_called_once()
        assert result.student_id == 1

    async def test_enroll_student_duplicate_user_id_raises(self):
        from app.modules.student_management.schemas import StudentCreate

        self.svc.student_repo.exists_by_user_id = AsyncMock(return_value=True)

        data = StudentCreate(
            user_id=UUID("00000000-0000-0000-0000-000000000001"),
        )
        with pytest.raises(DuplicateResourceError):
            await self.svc.enroll_student(data, _user())
        self.session.rollback.assert_called_once()

    async def test_enroll_student_duplicate_admission_number_raises(self):
        from app.modules.student_management.schemas import StudentCreate

        self.svc.student_repo.exists_by_user_id = AsyncMock(return_value=False)
        self.svc.student_repo.get_by_admission_number = AsyncMock(
            return_value=make_student(),
        )

        data = StudentCreate(
            user_id=UUID("00000000-0000-0000-0000-000000000001"),
            admission_number="TAKEN-001",
        )
        with pytest.raises(DuplicateResourceError):
            await self.svc.enroll_student(data, _user())
        self.session.rollback.assert_called_once()

    # ── get_student ──────────────────────────────────────────────────

    async def test_get_student_returns_response(self):
        student = make_student()
        self.svc.student_repo.get_with_contacts_and_documents = AsyncMock(
            return_value=student,
        )
        self.svc.student_repo.get_with_profile = AsyncMock(return_value=None)

        result = await self.svc.get_student(1, _user())
        assert result.student_id == 1

    async def test_get_student_not_found_raises(self):
        self.svc.student_repo.get_with_contacts_and_documents = AsyncMock(
            return_value=None,
        )
        with pytest.raises(StudentNotFoundError):
            await self.svc.get_student(999, _user())

    # ── update_student ───────────────────────────────────────────────

    async def test_update_student_applies_changes(self):
        from app.modules.student_management.schemas import StudentUpdate

        existing = make_student(roll_number="OLD")
        updated = make_student(roll_number="NEW")
        self.svc.student_repo.get = AsyncMock(return_value=existing)
        self.svc.student_repo.update = AsyncMock(return_value=updated)

        data = StudentUpdate(roll_number="NEW")
        await self.svc.update_student(1, data, _user())

        self.svc.student_repo.update.assert_called_once()
        self.svc.audit_repo.log_action.assert_called_once()
        self.session.commit.assert_called_once()

    async def test_update_student_not_found_raises(self):
        from app.modules.student_management.schemas import StudentUpdate

        self.svc.student_repo.get = AsyncMock(return_value=None)
        data = StudentUpdate(roll_number="X")
        with pytest.raises(StudentNotFoundError):
            await self.svc.update_student(999, data, _user())
        self.session.rollback.assert_called_once()

    # ── change_academic_status ───────────────────────────────────────

    async def test_change_status_active_to_inactive(self):
        from app.modules.student_management.schemas import (
            AcademicStatus,
            StudentStatusUpdate,
        )

        student = make_student(academic_status="active")
        updated = make_student(academic_status="inactive", is_active=False)
        self.svc.student_repo.get = AsyncMock(
            side_effect=[student, updated],
        )
        self.svc.student_repo.update_academic_status = AsyncMock()
        self.svc.student_repo.deactivate_student = AsyncMock()

        data = StudentStatusUpdate(academic_status=AcademicStatus.inactive)
        await self.svc.change_academic_status(1, data, _user())

        self.svc.student_repo.update_academic_status.assert_called_once()
        self.svc.student_repo.deactivate_student.assert_called_once()
        self.session.commit.assert_called_once()

    async def test_change_status_terminal_to_active_raises(self):
        """Terminal statuses (alumni, transferred_out, deceased) cannot transition."""
        from app.modules.student_management.schemas import (
            AcademicStatus,
            StudentStatusUpdate,
        )

        student = make_student(academic_status="alumni")
        self.svc.student_repo.get = AsyncMock(return_value=student)

        data = StudentStatusUpdate(academic_status=AcademicStatus.active)
        with pytest.raises(InvalidDataError):
            await self.svc.change_academic_status(1, data, _user())
        self.session.rollback.assert_called_once()

    # ── reactivate_student ───────────────────────────────────────────

    async def test_reactivate_terminal_status_raises(self):
        student = make_student(academic_status="transferred_out", is_active=False)
        self.svc.student_repo.get = AsyncMock(return_value=student)

        with pytest.raises(InvalidDataError):
            await self.svc.reactivate_student(1, _user())
        self.session.rollback.assert_called_once()

    async def test_reactivate_inactive_student_succeeds(self):
        student = make_student(academic_status="inactive", is_active=False)
        reactivated = make_student(academic_status="active", is_active=True)
        self.svc.student_repo.get = AsyncMock(
            side_effect=[student, reactivated],
        )
        self.svc.student_repo.activate_student = AsyncMock()
        self.svc.student_repo.update_academic_status = AsyncMock()

        await self.svc.reactivate_student(1, _user())
        self.svc.student_repo.activate_student.assert_called_once()
        self.svc.student_repo.update_academic_status.assert_called_once()
        self.session.commit.assert_called_once()


# ======================================================================
# 2. StudentClassService
# ======================================================================


class TestStudentClassService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.student_management.services.class_service import (
            StudentClassService,
        )

        self.session = mock_session
        self.svc = StudentClassService(mock_session)

        self.svc.student_repo = AsyncMock()
        self.svc.history_repo = AsyncMock()
        self.svc.audit_repo = AsyncMock()

    async def test_assign_to_class_happy_path(self):
        from app.modules.student_management.schemas import ClassHistoryCreate

        student = make_student(current_class_id=5)
        history = make_class_history(class_id=10)
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.history_repo.deactivate_all_for_student = AsyncMock()
        self.svc.history_repo.create = AsyncMock(return_value=history)
        self.svc.student_repo.update = AsyncMock()

        data = ClassHistoryCreate(class_id=10, academic_year_id=1)
        await self.svc.assign_to_class(1, data, _user())

        self.svc.history_repo.deactivate_all_for_student.assert_called_once()
        self.svc.history_repo.create.assert_called_once()
        self.svc.student_repo.update.assert_called_once()
        self.session.commit.assert_called_once()

    async def test_assign_same_class_returns_existing(self):
        """No-op guard: already in this class → return existing record."""
        from app.modules.student_management.schemas import ClassHistoryCreate

        student = make_student(current_class_id=10)
        existing = make_class_history(class_id=10, is_current=True)
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.history_repo.get_current_assignment = AsyncMock(
            return_value=existing,
        )

        data = ClassHistoryCreate(class_id=10, academic_year_id=1)
        await self.svc.assign_to_class(1, data, _user())

        # No history creation should occur
        self.svc.history_repo.create.assert_not_called()
        self.session.commit.assert_not_called()

    async def test_assign_to_class_student_not_found_raises(self):
        from app.modules.student_management.schemas import ClassHistoryCreate

        self.svc.student_repo.get = AsyncMock(return_value=None)
        data = ClassHistoryCreate(class_id=10, academic_year_id=1)
        with pytest.raises(StudentNotFoundError):
            await self.svc.assign_to_class(999, data, _user())
        self.session.rollback.assert_called_once()

    async def test_graduate_student_happy_path(self):
        student = make_student(academic_status="active")
        graduated = make_student(academic_status="graduated", is_active=False)
        self.svc.student_repo.get = AsyncMock(
            side_effect=[student, graduated],
        )
        self.svc.student_repo.update_academic_status = AsyncMock()
        self.svc.student_repo.deactivate_student = AsyncMock()
        self.svc.history_repo.deactivate_all_for_student = AsyncMock()

        await self.svc.graduate_student(1, _user())

        self.svc.student_repo.update_academic_status.assert_called_once()
        self.svc.student_repo.deactivate_student.assert_called_once()
        self.svc.history_repo.deactivate_all_for_student.assert_called_once()
        self.session.commit.assert_called_once()

    async def test_graduate_non_active_raises(self):
        """Only active students can be graduated."""
        student = make_student(academic_status="inactive")
        self.svc.student_repo.get = AsyncMock(return_value=student)

        with pytest.raises(InvalidDataError):
            await self.svc.graduate_student(1, _user())
        self.session.rollback.assert_called_once()

    async def test_get_class_history_returns_list(self):
        student = make_student()
        records = [make_class_history(), make_class_history(id=2)]
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.history_repo.get_history_for_student = AsyncMock(
            return_value=records,
        )

        result = await self.svc.get_class_history(1, _user())
        assert len(result) == 2


# ======================================================================
# 3. StudentGuardianService
# ======================================================================


class TestStudentGuardianService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.student_management.services.guardian_service import (
            StudentGuardianService,
        )

        self.session = mock_session
        self.svc = StudentGuardianService(mock_session)

        self.svc.student_repo = AsyncMock()
        self.svc.contact_repo = AsyncMock()
        self.svc.audit_repo = AsyncMock()

    # ── add_guardian ─────────────────────────────────────────────────

    async def test_add_guardian_happy_path(self):
        from app.modules.student_management.schemas import StudentContactCreate

        student = make_student()
        contact = make_contact()
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.contact_repo.create = AsyncMock(return_value=contact)

        data = StudentContactCreate(
            name="Ramesh Kumar",
            relationship_type="Father",
            phone="+919876543210",
        )
        await self.svc.add_guardian(1, data, _user())

        self.svc.contact_repo.create.assert_called_once()
        self.svc.audit_repo.log_action.assert_called_once()
        self.session.commit.assert_called_once()

    async def test_add_guardian_custody_violation_raises(self):
        """has_custody=False + can_pickup=True is forbidden."""
        from app.modules.student_management.schemas import StudentContactCreate

        student = make_student()
        self.svc.student_repo.get = AsyncMock(return_value=student)

        data = StudentContactCreate(
            name="Stranger",
            relationship_type="Other",
            phone="+919999999999",
            has_custody=False,
            can_pickup=True,
        )
        with pytest.raises(InvalidDataError):
            await self.svc.add_guardian(1, data, _user())
        self.session.rollback.assert_called_once()

    async def test_add_guardian_sets_primary(self):
        """When is_primary_contact=True, unset_primary is called first."""
        from app.modules.student_management.schemas import StudentContactCreate

        student = make_student()
        contact = make_contact(is_primary_contact=True)
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.contact_repo.unset_primary_for_student = AsyncMock()
        self.svc.contact_repo.create = AsyncMock(return_value=contact)

        data = StudentContactCreate(
            name="Primary Guardian",
            relationship_type="Mother",
            phone="+919876543211",
            is_primary_contact=True,
        )
        await self.svc.add_guardian(1, data, _user())

        self.svc.contact_repo.unset_primary_for_student.assert_called_once()

    async def test_add_guardian_student_not_found_raises(self):
        from app.modules.student_management.schemas import StudentContactCreate

        self.svc.student_repo.get = AsyncMock(return_value=None)
        data = StudentContactCreate(
            name="X", relationship_type="Father", phone="+910000000000",
        )
        with pytest.raises(StudentNotFoundError):
            await self.svc.add_guardian(999, data, _user())
        self.session.rollback.assert_called_once()

    # ── set_primary_guardian ─────────────────────────────────────────

    async def test_set_primary_guardian_happy_path(self):
        student = make_student()
        contact = make_contact(is_primary_contact=False)
        prev_primary = make_contact(id=2, is_primary_contact=True)

        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.contact_repo.get_by_id_for_student = AsyncMock(
            return_value=contact,
        )
        self.svc.contact_repo.get_primary_contact = AsyncMock(
            return_value=prev_primary,
        )
        self.svc.contact_repo.unset_primary_for_student = AsyncMock()

        await self.svc.set_primary_guardian(1, 1, _user())
        self.svc.contact_repo.unset_primary_for_student.assert_called_once()
        self.session.commit.assert_called_once()

    async def test_set_primary_guardian_contact_not_found_raises(self):
        student = make_student()
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.contact_repo.get_by_id_for_student = AsyncMock(
            return_value=None,
        )
        with pytest.raises(ResourceNotFoundError):
            await self.svc.set_primary_guardian(1, 999, _user())
        self.session.rollback.assert_called_once()

    # ── remove_guardian ──────────────────────────────────────────────

    async def test_remove_guardian_happy_path(self):
        student = make_student()
        contact = make_contact()
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.contact_repo.get_by_id_for_student = AsyncMock(
            return_value=contact,
        )
        self.svc.contact_repo.count_active_contacts = AsyncMock(return_value=2)

        await self.svc.remove_guardian(1, 1, _user())
        self.session.commit.assert_called_once()

    async def test_remove_sole_guardian_raises(self):
        """Cannot remove the last active guardian."""
        student = make_student()
        contact = make_contact()
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.contact_repo.get_by_id_for_student = AsyncMock(
            return_value=contact,
        )
        self.svc.contact_repo.count_active_contacts = AsyncMock(return_value=1)

        with pytest.raises(InvalidDataError):
            await self.svc.remove_guardian(1, 1, _user())
        self.session.rollback.assert_called_once()

    # ── validate_pickup_authorization ────────────────────────────────

    async def test_pickup_authorized(self):
        student = make_student()
        contact = make_contact(has_custody=True, can_pickup=True)
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.contact_repo.get_by_id_for_student = AsyncMock(
            return_value=contact,
        )

        result = await self.svc.validate_pickup_authorization(1, 1, _user())
        assert result["authorized"] is True

    async def test_pickup_denied_no_custody(self):
        student = make_student()
        contact = make_contact(has_custody=False, can_pickup=False)
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.contact_repo.get_by_id_for_student = AsyncMock(
            return_value=contact,
        )

        result = await self.svc.validate_pickup_authorization(1, 1, _user())
        assert result["authorized"] is False


# ======================================================================
# 4. StudentDocumentService
# ======================================================================


class TestStudentDocumentService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.student_management.services.document_service import (
            StudentDocumentService,
        )

        self.session = mock_session
        self.svc = StudentDocumentService(mock_session)

        self.svc.student_repo = AsyncMock()
        self.svc.doc_repo = AsyncMock()
        self.svc.audit_repo = AsyncMock()

    # ── register_document ────────────────────────────────────────────

    async def test_register_document_happy_path(self):
        from app.modules.student_management.schemas import StudentDocumentCreate

        student = make_student()
        doc = make_document()
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.doc_repo.get_by_storage_path = AsyncMock(return_value=None)
        self.svc.doc_repo.create = AsyncMock(return_value=doc)

        data = StudentDocumentCreate(
            document_type="aadhaar",
            document_name="aadhaar_card.jpg",
            storage_path="school-1/students/1/docs/aadhaar/aadhaar_card.jpg",
        )
        await self.svc.register_document(1, data, _user())

        self.svc.doc_repo.create.assert_called_once()
        self.svc.audit_repo.log_action.assert_called_once()
        self.session.commit.assert_called_once()

    async def test_register_document_duplicate_storage_path_raises(self):
        from app.modules.student_management.schemas import StudentDocumentCreate

        student = make_student()
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.doc_repo.get_by_storage_path = AsyncMock(
            return_value=make_document(),
        )

        data = StudentDocumentCreate(
            document_type="aadhaar",
            document_name="dup.jpg",
            storage_path="school-1/students/1/docs/aadhaar/dup.jpg",
        )
        with pytest.raises(DuplicateResourceError):
            await self.svc.register_document(1, data, _user())
        self.session.rollback.assert_called_once()

    async def test_register_document_student_not_found_raises(self):
        from app.modules.student_management.schemas import StudentDocumentCreate

        self.svc.student_repo.get = AsyncMock(return_value=None)
        data = StudentDocumentCreate(
            document_type="aadhaar",
            document_name="x.jpg",
            storage_path="x",
        )
        with pytest.raises(StudentNotFoundError):
            await self.svc.register_document(999, data, _user())
        self.session.rollback.assert_called_once()

    # ── verify_document ──────────────────────────────────────────────

    async def test_verify_document_happy_path(self):
        from app.modules.student_management.schemas import StudentDocumentVerify

        student = make_student()
        doc = make_document(is_verified=False)
        verified_doc = make_document(is_verified=True)
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.doc_repo.get_by_id_for_student = AsyncMock(return_value=doc)
        self.svc.doc_repo.mark_verified = AsyncMock(return_value=verified_doc)

        data = StudentDocumentVerify()
        await self.svc.verify_document(1, 1, data, _user())

        self.svc.doc_repo.mark_verified.assert_called_once()
        self.session.commit.assert_called_once()

    async def test_verify_already_verified_raises(self):
        """Re-verification is blocked."""
        from app.modules.student_management.schemas import StudentDocumentVerify

        student = make_student()
        doc = make_document(is_verified=True)
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.doc_repo.get_by_id_for_student = AsyncMock(return_value=doc)

        data = StudentDocumentVerify()
        with pytest.raises(InvalidDataError):
            await self.svc.verify_document(1, 1, data, _user())
        self.session.rollback.assert_called_once()

    # ── check_compliance ─────────────────────────────────────────────

    async def test_check_compliance_all_present(self):
        student = make_student()
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.doc_repo.list_by_student = AsyncMock(return_value=[
            make_document(document_type="aadhaar", is_verified=True),
            make_document(document_type="birth_certificate", is_verified=True),
            make_document(document_type="photo", is_verified=True),
        ])
        self.svc.doc_repo.count_by_document_type = AsyncMock(return_value={
            "aadhaar": 1, "birth_certificate": 1, "photo": 1,
        })

        result = await self.svc.check_compliance(1, _user())
        assert result["is_compliant"] is True
        assert result["missing_types"] == []

    async def test_check_compliance_missing_types(self):
        student = make_student()
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.doc_repo.list_by_student = AsyncMock(return_value=[
            make_document(document_type="photo"),
        ])
        self.svc.doc_repo.count_by_document_type = AsyncMock(return_value={
            "photo": 1,
        })

        result = await self.svc.check_compliance(1, _user())
        assert result["is_compliant"] is False
        assert "aadhaar" in result["missing_types"]
        assert "birth_certificate" in result["missing_types"]


# ======================================================================
# 5. StudentMeasurementService
# ======================================================================


class TestStudentMeasurementService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.student_management.services.measurement_service import (
            StudentMeasurementService,
        )

        self.session = mock_session
        self.svc = StudentMeasurementService(mock_session)

        self.svc.student_repo = AsyncMock()
        self.svc.measurement_repo = AsyncMock()
        self.svc.audit_repo = AsyncMock()

    async def test_upsert_create_path(self):
        from app.modules.student_management.schemas import StudentMeasurementUpsert

        student = make_student()
        record = make_measurement()
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.measurement_repo.get_by_student = AsyncMock(return_value=None)
        self.svc.measurement_repo.upsert = AsyncMock(return_value=record)

        data = StudentMeasurementUpsert(shirt_size="L")
        await self.svc.upsert_measurements(1, data, _user())

        self.svc.measurement_repo.upsert.assert_called_once()
        # Audit action should be CREATE
        call_args = self.svc.audit_repo.log_action.call_args[0][0]
        assert call_args["action"] == "CREATE"
        self.session.commit.assert_called_once()

    async def test_upsert_update_path(self):
        from app.modules.student_management.schemas import StudentMeasurementUpsert

        student = make_student()
        existing = make_measurement(shirt_size="M")
        updated = make_measurement(shirt_size="XL")
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.measurement_repo.get_by_student = AsyncMock(
            return_value=existing,
        )
        self.svc.measurement_repo.upsert = AsyncMock(return_value=updated)

        data = StudentMeasurementUpsert(shirt_size="XL")
        await self.svc.upsert_measurements(1, data, _user())

        # Audit action should be UPDATE
        call_args = self.svc.audit_repo.log_action.call_args[0][0]
        assert call_args["action"] == "UPDATE"
        self.session.commit.assert_called_once()

    async def test_upsert_student_not_found_raises(self):
        from app.modules.student_management.schemas import StudentMeasurementUpsert

        self.svc.student_repo.get = AsyncMock(return_value=None)
        data = StudentMeasurementUpsert(shirt_size="L")
        with pytest.raises(StudentNotFoundError):
            await self.svc.upsert_measurements(999, data, _user())
        self.session.rollback.assert_called_once()

    async def test_get_measurements_not_found(self):
        student = make_student()
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.measurement_repo.get_by_student = AsyncMock(return_value=None)

        result = await self.svc.get_measurements(1, _user())
        assert result is None


# ======================================================================
# 6. StudentBulkService
# ======================================================================


class TestStudentBulkService:

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.student_management.services.bulk_service import (
            StudentBulkService,
        )

        self.session = mock_session
        self.svc = StudentBulkService(mock_session)

        self.svc.student_repo = AsyncMock()
        self.svc.history_repo = AsyncMock()
        self.svc.audit_repo = AsyncMock()

    # ── bulk_enroll ──────────────────────────────────────────────────

    async def test_bulk_enroll_happy_path(self):
        student1 = make_student(student_id=1)
        student2 = make_student(student_id=2)
        self.svc.student_repo.exists_by_user_id = AsyncMock(return_value=False)
        self.svc.student_repo.bulk_create_students = AsyncMock(
            return_value=[student1, student2],
        )
        self.svc.student_repo.search_students = AsyncMock(
            return_value=([], 0),
        )
        self.svc.student_repo.get_by_admission_number = AsyncMock(
            return_value=None,
        )

        data = [
            {"user_id": UUID("00000000-0000-0000-0000-000000000001")},
            {"user_id": UUID("00000000-0000-0000-0000-000000000002")},
        ]
        result = await self.svc.bulk_enroll(data, _user())

        assert result["enrolled_count"] == 2
        self.session.commit.assert_called_once()

    async def test_bulk_enroll_empty_batch_raises(self):
        with pytest.raises(InvalidDataError):
            await self.svc.bulk_enroll([], _user())

    async def test_bulk_enroll_duplicate_in_batch_raises(self):
        """Duplicate user_id within the same batch fails the whole batch."""
        uid = UUID("00000000-0000-0000-0000-000000000001")
        data = [
            {"user_id": uid},
            {"user_id": uid},
        ]
        with pytest.raises(InvalidDataError):
            await self.svc.bulk_enroll(data, _user())
        self.session.rollback.assert_called_once()

    async def test_bulk_enroll_existing_user_raises(self):
        """Duplicate user_id against existing DB students fails."""
        self.svc.student_repo.exists_by_user_id = AsyncMock(return_value=True)

        data = [
            {"user_id": UUID("00000000-0000-0000-0000-000000000001")},
        ]
        with pytest.raises(DuplicateResourceError):
            await self.svc.bulk_enroll(data, _user())
        self.session.rollback.assert_called_once()

    # ── preview_promotion ────────────────────────────────────────────

    async def test_preview_promotion_read_only(self):
        row = MagicMock()
        row.student_id = 1
        row.admission_number = "2026-0001"
        row.first_name = "Ravi"
        row.last_name = "Kumar"
        row.current_class_id = 10
        self.svc.student_repo.list_with_profile = AsyncMock(
            return_value=[row],
        )

        result = await self.svc.preview_promotion(10, 11, 1, _user())

        assert result["student_count"] == 1
        # No commit — read-only
        self.session.commit.assert_not_called()

    # ── bulk_deactivate ──────────────────────────────────────────────

    async def test_bulk_deactivate_skips_inactive(self):
        active = make_student(student_id=1, is_active=True)
        inactive = make_student(student_id=2, is_active=False)

        self.svc.student_repo.get = AsyncMock(
            side_effect=[active, inactive],
        )
        self.svc.student_repo.deactivate_student = AsyncMock()
        self.svc.history_repo.deactivate_all_for_student = AsyncMock()

        result = await self.svc.bulk_deactivate([1, 2], "batch_transfer", _user())

        assert result["deactivated_count"] == 1
        assert 2 in result["skipped_ids"]
        self.session.commit.assert_called_once()


# ======================================================================
# 7. Student Achievement Service Tests
# ======================================================================


class TestStudentAchievementService:
    """Tests for achievement-related methods on StudentService."""

    @pytest.fixture(autouse=True)
    def _setup(self, mock_session):
        from app.modules.student_management.services.student_service import (
            StudentService,
        )

        self.session = mock_session
        self.svc = StudentService(mock_session)
        self.svc.student_repo = AsyncMock()
        self.svc.contact_repo = AsyncMock()
        self.svc.document_repo = AsyncMock()
        self.svc.history_repo = AsyncMock()
        self.svc.measurement_repo = AsyncMock()
        self.svc.achievement_repo = AsyncMock()
        self.svc.audit_repo = AsyncMock()

    # ── list_student_achievements ─────────────────────────────────────

    async def test_list_achievements_admin_returns_list(self):
        achievements = [make_achievement(id=i) for i in (1, 2)]
        self.svc.achievement_repo.list_achievements = AsyncMock(
            return_value=achievements,
        )
        result = await self.svc.list_student_achievements(
            student_id=1, school_id=1, current_user=_user(),
        )
        assert len(result) == 2
        self.svc.achievement_repo.list_achievements.assert_awaited_once()

    async def test_list_achievements_parent_with_access(self):
        achievements = [make_achievement()]
        self.svc.achievement_repo.check_parent_student_access = AsyncMock(
            return_value=True,
        )
        self.svc.achievement_repo.list_achievements = AsyncMock(
            return_value=achievements,
        )
        parent_user = _user(role="parent")
        result = await self.svc.list_student_achievements(
            student_id=1, school_id=1, current_user=parent_user,
        )
        assert len(result) == 1

    async def test_list_achievements_parent_without_access_raises_403(self):
        from fastapi import HTTPException

        self.svc.achievement_repo.check_parent_student_access = AsyncMock(
            return_value=False,
        )
        parent_user = _user(role="parent")
        with pytest.raises(HTTPException) as exc_info:
            await self.svc.list_student_achievements(
                student_id=1, school_id=1, current_user=parent_user,
            )
        assert exc_info.value.status_code == 403

    # ── award_achievement ─────────────────────────────────────────────

    async def test_award_achievement_success(self):
        student = make_student()
        achievement = make_achievement()
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.achievement_repo.create_achievement = AsyncMock(
            return_value=achievement,
        )
        result = await self.svc.award_achievement(
            student_id=1,
            school_id=1,
            data={"title": "Best Student", "academic_year_id": 5},
            awarded_by_user_id="00000000-0000-0000-0000-000000000099",
        )
        assert result is not None
        self.session.commit.assert_awaited_once()

    async def test_award_achievement_student_not_found_raises(self):
        self.svc.student_repo.get = AsyncMock(return_value=None)
        with pytest.raises(StudentNotFoundError):
            await self.svc.award_achievement(
                student_id=999,
                school_id=1,
                data={"title": "Award", "academic_year_id": 5},
                awarded_by_user_id="00000000-0000-0000-0000-000000000099",
            )
        self.session.rollback.assert_awaited_once()

    async def test_award_achievement_rolls_back_on_generic_error(self):
        student = make_student()
        self.svc.student_repo.get = AsyncMock(return_value=student)
        self.svc.achievement_repo.create_achievement = AsyncMock(
            side_effect=RuntimeError("DB error"),
        )
        with pytest.raises(RuntimeError):
            await self.svc.award_achievement(
                student_id=1,
                school_id=1,
                data={"title": "X", "academic_year_id": 5},
                awarded_by_user_id="00000000-0000-0000-0000-000000000099",
            )
        self.session.rollback.assert_awaited_once()

    # ── verify_achievement ────────────────────────────────────────────

    async def test_verify_achievement_success(self):
        achievement = make_achievement(is_verified=False)
        self.svc.achievement_repo.get_achievement = AsyncMock(
            return_value=achievement,
        )
        result = await self.svc.verify_achievement(
            achievement_id=1, school_id=1,
        )
        assert result.is_verified is True
        self.session.flush.assert_awaited()
        self.session.commit.assert_awaited_once()

    async def test_verify_achievement_not_found_raises(self):
        self.svc.achievement_repo.get_achievement = AsyncMock(
            return_value=None,
        )
        with pytest.raises(ResourceNotFoundError):
            await self.svc.verify_achievement(
                achievement_id=999, school_id=1,
            )
        self.session.rollback.assert_awaited_once()

    async def test_verify_achievement_already_verified_raises(self):
        achievement = make_achievement(is_verified=True)
        self.svc.achievement_repo.get_achievement = AsyncMock(
            return_value=achievement,
        )
        with pytest.raises(InvalidDataError, match="already verified"):
            await self.svc.verify_achievement(
                achievement_id=1, school_id=1,
            )
        self.session.rollback.assert_awaited_once()
