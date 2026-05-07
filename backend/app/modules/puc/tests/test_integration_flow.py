"""PUC Module — End-to-End Integration Tests.

Tests the full PUC lifecycle through service layer with mocked AsyncSession:
  Combination → Enrollment → Offering → Schedule → Session Generation →
  Attendance → Cascade → IA Config → IA Marks → Eligibility →
  Board Exam → Report Card

Each test independently constructs its service, replaces repo attributes
with AsyncMock, and verifies business logic + commit/rollback behaviour.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import UUID

import pytest

from app.modules.puc.services.attendance_service import (
    CascadeResult,
    PucAttendanceService,
    PucCascadeAttendanceService,
)
from app.modules.puc.services.combination_service import PucCombinationService
from app.modules.puc.services.eligibility_service import PucEligibilityService
from app.modules.puc.services.enrollment_service import PucEnrollmentService
from app.modules.puc.services.exam_service import PucBoardExamService
from app.modules.puc.services.ia_service import PucIaComputationService, PucIaConfigService
from app.modules.puc.services.offering_service import PucOfferingService
from app.modules.puc.services.report_service import PucReportCardService
from app.modules.puc.services.schedule_service import (
    PucScheduleService,
    PucSessionGenerationService,
)

from app.modules.puc.schemas.combination import (
    CombinationCreate,
    CombinationSubjectCreate,
)
from app.modules.puc.schemas.enrollment import (
    OfferingStudentCreate,
    SubjectOfferingCreate,
)
from app.modules.puc.schemas.schedule import ScheduleCreate
from app.modules.puc.schemas.attendance import SubjectAttendanceCreate
from app.modules.puc.schemas.assessment import IaConfigCreate, InternalAssessmentCreate
from app.modules.puc.schemas.exam import BoardExamAttemptCreate

from app.core.exceptions import DuplicateResourceError, InvalidDataError

from .conftest import (
    ACADEMIC_YEAR_ID,
    ACTOR_ID,
    SCHOOL_ID,
    STUDENT_ID,
    SUBJECT_IDS,
    _Attr,
    make_attendance,
    make_board_exam_attempt,
    make_combination,
    make_combination_subject,
    make_eligibility_snapshot,
    make_ia_config,
    make_internal_assessment,
    make_offering,
    make_offering_student,
    make_schedule,
    make_session,
    make_student_subject,
)


# ======================================================================
# Helpers
# ======================================================================


def _six_combo_subjects(combination_id: int = 1) -> list[_Attr]:
    """Build 6 combination subjects (2 language + 4 optional)."""
    roles = [
        ("language_1", "part_i"),
        ("language_2", "part_i"),
        ("optional_1", "part_ii"),
        ("optional_2", "part_ii"),
        ("optional_3", "part_ii"),
        ("optional_4", "part_ii"),
    ]
    return [
        make_combination_subject(
            id=i + 1,
            combination_id=combination_id,
            subject_id=SUBJECT_IDS[i],
            subject_role=role,
            part=part,
        )
        for i, (role, part) in enumerate(roles)
    ]


def _valid_combination_create_payload() -> CombinationCreate:
    """Build a valid CombinationCreate that passes all Pydantic validators."""
    subjects = [
        CombinationSubjectCreate(
            subject_id=SUBJECT_IDS[0], part="part_i", subject_role="language_1",
        ),
        CombinationSubjectCreate(
            subject_id=SUBJECT_IDS[1], part="part_i", subject_role="language_2",
        ),
        CombinationSubjectCreate(
            subject_id=SUBJECT_IDS[2], part="part_ii", subject_role="optional_1",
        ),
        CombinationSubjectCreate(
            subject_id=SUBJECT_IDS[3], part="part_ii", subject_role="optional_2",
        ),
        CombinationSubjectCreate(
            subject_id=SUBJECT_IDS[4], part="part_ii", subject_role="optional_3",
        ),
        CombinationSubjectCreate(
            subject_id=SUBJECT_IDS[5], part="part_ii", subject_role="optional_4",
        ),
    ]
    return CombinationCreate(
        academic_year_id=ACADEMIC_YEAR_ID,
        stream_id=1,
        code="PCMC",
        name="Physics Chemistry Maths CS",
        subjects=subjects,
    )


# ======================================================================
# 12-Step Lifecycle Tests
# ======================================================================


class TestPucIntegrationFlow:
    """Full PUC lifecycle — one test per step, all mocked."""

    # ------------------------------------------------------------------
    # Step 1: Create combination
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step_01_create_combination(self, mock_session):
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()

        combo_subjects = _six_combo_subjects()
        combo_with_subjects = make_combination(combination_subjects=combo_subjects)

        svc.combination_repo.list.return_value = []  # no duplicate
        svc.combination_repo.create.return_value = make_combination()
        svc.combo_subject_repo.bulk_create_subjects.return_value = None
        svc.combination_repo.get_by_id_with_subjects.return_value = combo_with_subjects

        payload = _valid_combination_create_payload()
        result = await svc.create_combination(
            school_id=SCHOOL_ID, payload=payload, actor_id=ACTOR_ID,
        )

        assert result.id == 1
        assert result.school_id == SCHOOL_ID
        assert len(result.combination_subjects) == 6
        mock_session.commit.assert_awaited_once()
        svc.combination_repo.create.assert_awaited_once()
        svc.combo_subject_repo.bulk_create_subjects.assert_awaited_once()

    # ------------------------------------------------------------------
    # Step 2: Enroll student
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step_02_enroll_student(self, mock_session):
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        combo = make_combination(is_active=True, is_sanctioned=True, max_students=None)
        svc.combination_repo.get_by_id.return_value = combo

        # No existing enrollment
        svc.student_subject_repo.get_student_subjects.return_value = []

        # Return 6 combination subjects
        combo_subjects = _six_combo_subjects()
        svc.combo_subject_repo.get_by_combination.return_value = combo_subjects

        # No existing row for each subject — create fresh
        svc.student_subject_repo.get_student_subject_by_key.return_value = None

        created_records = [
            make_student_subject(
                id=i + 1, subject_id=SUBJECT_IDS[i], subject_role=cs.subject_role,
            )
            for i, cs in enumerate(combo_subjects)
        ]
        svc.student_subject_repo.create.side_effect = created_records

        result = await svc.enroll_student(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            combination_id=1,
            actor_id=ACTOR_ID,
        )

        assert len(result) == 6
        assert result[0].student_id == STUDENT_ID
        mock_session.commit.assert_awaited_once()
        assert svc.student_subject_repo.create.await_count == 6

    # ------------------------------------------------------------------
    # Step 3: Create offering
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step_03_create_offering(self, mock_session):
        svc = PucOfferingService(mock_session)
        svc.offering_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        offering = make_offering()
        svc.offering_repo.create.return_value = offering
        # For _get_offering_response after create
        svc.offering_repo.get_by_id.return_value = offering
        svc.offering_repo.get_students_in_offering.return_value = []

        payload = SubjectOfferingCreate(
            academic_year_id=ACADEMIC_YEAR_ID,
            subject_id=SUBJECT_IDS[0],
            teacher_id=10,
        )
        result = await svc.create_offering(
            school_id=SCHOOL_ID, payload=payload, actor_id=ACTOR_ID,
        )

        assert result.id == 1
        assert result.subject_id == SUBJECT_IDS[0]
        mock_session.commit.assert_awaited_once()
        svc.offering_repo.create.assert_awaited_once()

    # ------------------------------------------------------------------
    # Step 4: Assign student to offering
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step_04_assign_student_to_offering(self, mock_session):
        svc = PucOfferingService(mock_session)
        svc.offering_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        offering = make_offering(subject_id=SUBJECT_IDS[0], max_students=None)
        svc.offering_repo.get_by_id.return_value = offering

        # Student is enrolled in this subject
        svc.student_subject_repo.get_student_subjects.return_value = [
            make_student_subject(subject_id=SUBJECT_IDS[0]),
        ]

        # Not already in any offering
        svc.offering_student_repo.get_by_offering_student.return_value = None
        svc.offering_student_repo.get_active_for_student_subject_year.return_value = None

        # Fresh insert
        os_record = make_offering_student(subject_id=SUBJECT_IDS[0])
        svc.offering_student_repo.create.return_value = os_record

        payload = OfferingStudentCreate(
            offering_id=1,
            student_id=STUDENT_ID,
            subject_id=SUBJECT_IDS[0],
            academic_year_id=ACADEMIC_YEAR_ID,
        )
        result = await svc.assign_student_to_offering(
            school_id=SCHOOL_ID, payload=payload, actor_id=ACTOR_ID,
        )

        assert result.student_id == STUDENT_ID
        assert result.offering_id == 1
        mock_session.commit.assert_awaited_once()

    # ------------------------------------------------------------------
    # Step 5: Create schedule
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step_05_create_schedule(self, mock_session):
        svc = PucScheduleService(mock_session)
        svc.schedule_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        offering = make_offering(teacher_id=10)
        svc.offering_repo.get_by_id.return_value = offering

        # No conflicts
        svc.schedule_repo.get_schedules_for_conflict_check.return_value = []

        schedule = make_schedule()
        svc.schedule_repo.create.return_value = schedule

        payload = ScheduleCreate(
            academic_year_id=ACADEMIC_YEAR_ID,
            offering_id=1,
            day_of_week=0,
            period_number=1,
        )
        result = await svc.create_schedule(
            school_id=SCHOOL_ID, payload=payload, actor_id=ACTOR_ID,
        )

        assert result.id == 1
        assert result.day_of_week == 0
        mock_session.commit.assert_awaited_once()

    # ------------------------------------------------------------------
    # Step 6: Generate sessions
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step_06_generate_sessions(self, mock_session):
        svc = PucSessionGenerationService(mock_session)
        svc.schedule_repo = AsyncMock()
        svc.session_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        # Return one active schedule for Monday (day_of_week=0)
        schedule = make_schedule(day_of_week=0, period_number=1, offering_id=1)
        svc.schedule_repo.list.return_value = [schedule]

        # Offering type mapping
        offering = make_offering(offering_type="theory")
        svc.offering_repo.get_by_id.return_value = offering

        # No existing sessions
        svc.session_repo.get_existing_session_keys.return_value = set()
        svc.session_repo.bulk_create_sessions.return_value = None

        # Date range spanning one week (Mon 2026-01-05 to Sun 2026-01-11)
        start = dt.date(2026, 1, 5)  # Monday
        end = dt.date(2026, 1, 11)  # Sunday

        result = await svc.generate_sessions(
            school_id=SCHOOL_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            start_date=start,
            end_date=end,
            actor_id=ACTOR_ID,
        )

        assert result.created_count == 1  # One Monday in the range
        assert result.skipped_count == 0
        mock_session.commit.assert_awaited_once()
        svc.session_repo.bulk_create_sessions.assert_awaited_once()

    # ------------------------------------------------------------------
    # Step 7: Mark attendance
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step_07_mark_attendance(self, mock_session):
        svc = PucAttendanceService(mock_session)
        svc.attendance_repo = AsyncMock()
        svc.session_repo = AsyncMock()
        svc.offering_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        today = dt.date.today()
        session_obj = make_session(session_date=today, is_cancelled=False, offering_id=1)
        svc.session_repo.get_by_id.return_value = session_obj

        # Student is active member of offering
        membership = make_offering_student(is_active=True)
        svc.offering_student_repo.get_by_offering_student.return_value = membership

        # No existing attendance → insert
        svc.attendance_repo.get_by_student_and_session.return_value = None

        attendance = make_attendance(status="present", attendance_date=today)
        svc.attendance_repo.create.return_value = attendance

        payload = SubjectAttendanceCreate(
            student_id=STUDENT_ID,
            session_id=1,
            subject_id=SUBJECT_IDS[0],
            offering_id=1,
            attendance_date=today,
            status="present",
        )
        result = await svc.mark_attendance(
            school_id=SCHOOL_ID, payload=payload, actor_id=ACTOR_ID,
        )

        assert result.status == "present"
        assert result.student_id == STUDENT_ID
        mock_session.commit.assert_awaited_once()
        svc.attendance_repo.create.assert_awaited_once()

    # ------------------------------------------------------------------
    # Step 8: Cascade daily to subject attendance
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step_08_cascade_attendance(self, mock_session):
        svc = PucCascadeAttendanceService(mock_session)
        svc.attendance_repo = AsyncMock()
        svc.session_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        today = dt.date.today()

        # Student has one active offering membership
        membership = make_offering_student(offering_id=1, subject_id=SUBJECT_IDS[0])
        svc.offering_student_repo.get_active_for_student_year.return_value = [membership]

        # One non-cancelled session on this date
        sess = make_session(id=10, offering_id=1, session_date=today, session_type="theory")
        svc.session_repo.get_sessions_for_date.return_value = [sess]

        # No existing cascade or manual records
        svc.attendance_repo.get_cascade_records_for_student_date.return_value = []
        svc.attendance_repo.get_manual_session_ids_for_student_date.return_value = set()

        svc.attendance_repo.create.return_value = None

        result: CascadeResult = await svc.cascade_daily_to_subject(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            attendance_date=today,
            daily_status="present",
            cascade_source="daily_import",
            academic_year_id=ACADEMIC_YEAR_ID,
        )

        assert result.cascaded_count == 1
        assert result.skipped_count == 0
        mock_session.commit.assert_awaited_once()
        svc.attendance_repo.create.assert_awaited_once()

    # ------------------------------------------------------------------
    # Step 9a: Create IA config
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step_09a_create_ia_config(self, mock_session):
        svc = PucIaConfigService(mock_session)
        svc.ia_config_repo = AsyncMock()

        # Existing weightage is zero
        svc.ia_config_repo.get_total_weightage.return_value = Decimal("0")

        config = make_ia_config(
            component_key="test_1", display_name="Unit Test 1",
            max_marks=Decimal("25.00"), weightage=Decimal("10.00"),
        )
        svc.ia_config_repo.create.return_value = config

        payload = IaConfigCreate(
            academic_year_id=ACADEMIC_YEAR_ID,
            component_key="test_1",
            display_name="Unit Test 1",
            max_marks=Decimal("25"),
            weightage=Decimal("10"),
        )
        result = await svc.create_config(
            school_id=SCHOOL_ID, payload=payload, actor_id=ACTOR_ID,
        )

        assert result.component_key == "test_1"
        assert result.weightage == Decimal("10.00")
        mock_session.commit.assert_awaited_once()

    # ------------------------------------------------------------------
    # Step 9b: Record IA assessment
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step_09b_record_ia_assessment(self, mock_session):
        svc = PucIaComputationService(mock_session)
        svc.assessment_repo = AsyncMock()
        svc.ia_config_repo = AsyncMock()

        # Effective config exists
        config = make_ia_config(
            component_key="test_1", max_marks=Decimal("25.00"),
            weightage=Decimal("10.00"),
        )
        svc.ia_config_repo.get_configs_for_subject_resolution.return_value = [config]

        # No existing assessment
        svc.assessment_repo.get_by_natural_key.return_value = None

        assessment = make_internal_assessment(
            component_key="test_1", marks_obtained=Decimal("20.00"),
            max_marks=Decimal("25.00"),
        )
        svc.assessment_repo.create.return_value = assessment

        payload = InternalAssessmentCreate(
            student_id=STUDENT_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            subject_id=SUBJECT_IDS[0],
            component_key="test_1",
            max_marks=Decimal("25"),
        )
        result = await svc.record_assessment(
            school_id=SCHOOL_ID, payload=payload, actor_id=ACTOR_ID,
        )

        assert result.component_key == "test_1"
        mock_session.commit.assert_awaited_once()
        svc.assessment_repo.create.assert_awaited_once()

    # ------------------------------------------------------------------
    # Step 10: Compute eligibility
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step_10_compute_eligibility(self, mock_session):
        svc = PucEligibilityService(mock_session)
        svc.eligibility_repo = AsyncMock()
        svc.attendance_repo = AsyncMock()
        svc.assessment_repo = AsyncMock()
        svc.ia_config_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()

        # Student is enrolled
        enrollment = make_student_subject(
            subject_id=SUBJECT_IDS[0], combination_id=1, is_active=True,
        )
        svc.student_subject_repo.get_student_subject_by_key.return_value = enrollment

        # Combination subject (no practical)
        combo_subj = make_combination_subject(has_practical=False)
        svc.combo_subject_repo.get_by_combination_and_subject.return_value = combo_subj

        # Theory attendance: 18/20 = 90%
        svc.attendance_repo.get_attendance_summary_by_session_type.return_value = {
            "total_sessions": 20,
            "attended_sessions": 18,
            "attendance_percentage": 90.0,
        }

        # IA configs + records for weighted IA total
        config = make_ia_config(
            component_key="test_1", max_marks=Decimal("25.00"),
            weightage=Decimal("10.00"), subject_id=None,
        )
        svc.ia_config_repo.get_configs_for_subject_resolution.return_value = [config]
        assessment = make_internal_assessment(
            component_key="test_1", marks_obtained=Decimal("20.00"),
            max_marks=Decimal("25.00"),
        )
        svc.assessment_repo.get_student_ia.return_value = [assessment]

        # Eligibility repo creates snapshot
        snapshot = make_eligibility_snapshot(
            theory_attendance_pct=Decimal("90.00"), is_eligible=True,
        )
        svc.eligibility_repo.create.return_value = snapshot

        result = await svc.compute_eligibility(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            subject_id=SUBJECT_IDS[0],
            academic_year_id=ACADEMIC_YEAR_ID,
            actor_id=ACTOR_ID,
        )

        assert result.is_eligible is True
        assert result.theory_attendance_pct == Decimal("90.00")
        mock_session.commit.assert_awaited_once()

    # ------------------------------------------------------------------
    # Step 11: Create board exam attempt
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step_11_create_exam_attempt(self, mock_session):
        svc = PucBoardExamService(mock_session)
        svc.exam_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        # Enrollment exists
        enrollment = make_student_subject(
            subject_id=SUBJECT_IDS[0], is_active=True,
        )
        svc.student_subject_repo.get_student_subject_by_key.return_value = enrollment

        # No duplicate
        svc.exam_repo.get_attempt_by_natural_key.return_value = None

        attempt = make_board_exam_attempt(
            theory_marks=Decimal("55.00"),
            is_best_attempt=False,
        )
        svc.exam_repo.create.return_value = attempt

        # _recompute_best: returns this single attempt
        svc.exam_repo.get_all_attempts_for_year.return_value = [attempt]
        svc.exam_repo.clear_best_flags.return_value = None
        svc.exam_repo.update.return_value = None

        # Re-fetch with correct best flag
        refreshed = make_board_exam_attempt(is_best_attempt=True)
        svc.exam_repo.get_by_id.return_value = refreshed

        payload = BoardExamAttemptCreate(
            student_id=STUDENT_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            subject_id=SUBJECT_IDS[0],
            puc_year=1,
            attempt_number=1,
            theory_marks=Decimal("55"),
        )
        result = await svc.create_attempt(
            school_id=SCHOOL_ID, payload=payload, actor_id=ACTOR_ID,
        )

        assert result.is_best_attempt is True
        assert result.theory_marks == Decimal("55.00")
        mock_session.commit.assert_awaited_once()

    # ------------------------------------------------------------------
    # Step 12: Generate student report card (read-only — no commit)
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_step_12_generate_student_report(self, mock_session):
        svc = PucReportCardService(mock_session)
        svc.exam_repo = AsyncMock()
        svc.assessment_repo = AsyncMock()
        svc.ia_config_repo = AsyncMock()
        svc.eligibility_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()

        # Student enrolled in one subject (simplified test)
        enrollment = make_student_subject(
            subject_id=SUBJECT_IDS[0], combination_id=1, subject=None,
        )
        svc.student_subject_repo.get_student_subjects.return_value = [enrollment]

        # Best exam attempt
        attempt = make_board_exam_attempt(
            subject_id=SUBJECT_IDS[0],
            theory_marks=Decimal("55.00"),
            theory_max=Decimal("70.00"),
            practical_marks=None,
            practical_max=None,
            ia_marks=Decimal("16.00"),
            ia_max=Decimal("20.00"),
        )
        svc.exam_repo.get_best_attempts_batch.return_value = [attempt]

        # IA configs
        config = make_ia_config(
            component_key="test_1", max_marks=Decimal("25.00"),
            weightage=Decimal("20.00"), subject_id=None,
        )
        svc.ia_config_repo.get_configs_for_subjects_batch.return_value = [config]

        # IA records
        ia_rec = make_internal_assessment(
            subject_id=SUBJECT_IDS[0],
            component_key="test_1",
            marks_obtained=Decimal("20.00"),
            max_marks=Decimal("25.00"),
        )
        svc.assessment_repo.get_all_student_ia_for_year.return_value = [ia_rec]

        # Eligibility: eligible
        snapshot = make_eligibility_snapshot(
            subject_id=SUBJECT_IDS[0], is_eligible=True,
        )
        svc.eligibility_repo.get_latest_per_subject.return_value = [snapshot]

        # Combination subjects
        svc.combo_subject_repo.get_by_combination.return_value = _six_combo_subjects()

        result = await svc.generate_student_report(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            puc_year=1,
        )

        assert result.student_id == STUDENT_ID
        assert result.puc_year == 1
        assert len(result.subjects) == 1
        assert result.subjects[0].has_exam_attempt is True
        assert result.overall_eligible is True
        # READ-ONLY: commit must NOT be called
        mock_session.commit.assert_not_awaited()


# ======================================================================
# Negative & Edge-Case Tests
# ======================================================================


class TestPucNegativeCases:
    """Negative tests for error paths and rollback verification."""

    # ------------------------------------------------------------------
    # Duplicate enrollment raises DuplicateResourceError
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_enroll_student_duplicate_raises(self, mock_session):
        svc = PucEnrollmentService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        combo = make_combination(is_active=True, is_sanctioned=True)
        svc.combination_repo.get_by_id.return_value = combo

        # Student already has active enrollment
        existing = [make_student_subject(subject_id=SUBJECT_IDS[0])]
        svc.student_subject_repo.get_student_subjects.return_value = existing

        with pytest.raises(DuplicateResourceError):
            await svc.enroll_student(
                school_id=SCHOOL_ID,
                student_id=STUDENT_ID,
                academic_year_id=ACADEMIC_YEAR_ID,
                combination_id=1,
                actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_awaited_once()
        mock_session.commit.assert_not_awaited()

    # ------------------------------------------------------------------
    # Deactivate combination blocked by active enrollments
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_deactivate_combination_blocked_by_enrollments(self, mock_session):
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        combo = make_combination(is_active=True, academic_year_id=ACADEMIC_YEAR_ID)
        svc.combination_repo.get_by_id.return_value = combo

        # Active students exist
        svc.student_subject_repo.count_active_by_combination.return_value = 5

        with pytest.raises(InvalidDataError, match="active student enrollments"):
            await svc.deactivate_combination(
                school_id=SCHOOL_ID, combination_id=1, actor_id=ACTOR_ID,
            )

        mock_session.commit.assert_not_awaited()

    # ------------------------------------------------------------------
    # Multi-tenant isolation: wrong school_id returns nothing
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_multi_tenant_isolation_returns_empty(self, mock_session):
        svc = PucCombinationService(mock_session)
        svc.combination_repo = AsyncMock()

        # school_id=999 has no combinations
        svc.combination_repo.list_with_subjects.return_value = []

        result = await svc.list_combinations(
            school_id=999,
            academic_year_id=ACADEMIC_YEAR_ID,
        )

        assert result == []
        svc.combination_repo.list_with_subjects.assert_awaited_once_with(
            school_id=999,
            academic_year_id=ACADEMIC_YEAR_ID,
            stream_id=None,
            limit=50,
            offset=0,
        )

    # ------------------------------------------------------------------
    # Report card service never commits (read-only)
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_report_card_no_commit(self, mock_session):
        svc = PucReportCardService(mock_session)
        svc.exam_repo = AsyncMock()
        svc.assessment_repo = AsyncMock()
        svc.ia_config_repo = AsyncMock()
        svc.eligibility_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()
        svc.combo_subject_repo = AsyncMock()

        # No enrollments → empty report
        svc.student_subject_repo.get_student_subjects.return_value = []

        result = await svc.generate_student_report(
            school_id=SCHOOL_ID,
            student_id=STUDENT_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            puc_year=1,
        )

        assert result.subjects == []
        assert result.overall_pass is False
        mock_session.commit.assert_not_awaited()

    # ------------------------------------------------------------------
    # Exam duplicate attempt raises DuplicateResourceError
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_create_exam_attempt_duplicate_raises(self, mock_session):
        svc = PucBoardExamService(mock_session)
        svc.exam_repo = AsyncMock()
        svc.student_subject_repo = AsyncMock()

        enrollment = make_student_subject(is_active=True)
        svc.student_subject_repo.get_student_subject_by_key.return_value = enrollment

        # Attempt already exists
        existing = make_board_exam_attempt()
        svc.exam_repo.get_attempt_by_natural_key.return_value = existing

        payload = BoardExamAttemptCreate(
            student_id=STUDENT_ID,
            academic_year_id=ACADEMIC_YEAR_ID,
            subject_id=SUBJECT_IDS[0],
            puc_year=1,
            attempt_number=1,
            theory_marks=Decimal("55"),
        )

        with pytest.raises(DuplicateResourceError):
            await svc.create_attempt(
                school_id=SCHOOL_ID, payload=payload, actor_id=ACTOR_ID,
            )

        mock_session.commit.assert_not_awaited()

    # ------------------------------------------------------------------
    # IA config weightage exceeds cap raises InvalidDataError
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_ia_config_weightage_exceeds_cap(self, mock_session):
        svc = PucIaConfigService(mock_session)
        svc.ia_config_repo = AsyncMock()

        # Existing total is already 15
        svc.ia_config_repo.get_total_weightage.return_value = Decimal("15")

        payload = IaConfigCreate(
            academic_year_id=ACADEMIC_YEAR_ID,
            component_key="test_3",
            display_name="Unit Test 3",
            max_marks=Decimal("25"),
            weightage=Decimal("10"),  # 15 + 10 = 25 > 20
        )

        with pytest.raises(InvalidDataError, match="exceed"):
            await svc.create_config(
                school_id=SCHOOL_ID, payload=payload, actor_id=ACTOR_ID,
            )

        mock_session.commit.assert_not_awaited()

    # ------------------------------------------------------------------
    # Attendance on cancelled session raises InvalidDataError
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_mark_attendance_cancelled_session_raises(self, mock_session):
        svc = PucAttendanceService(mock_session)
        svc.attendance_repo = AsyncMock()
        svc.session_repo = AsyncMock()
        svc.offering_repo = AsyncMock()
        svc.offering_student_repo = AsyncMock()

        today = dt.date.today()
        session_obj = make_session(session_date=today, is_cancelled=True)
        svc.session_repo.get_by_id.return_value = session_obj

        payload = SubjectAttendanceCreate(
            student_id=STUDENT_ID,
            session_id=1,
            subject_id=SUBJECT_IDS[0],
            offering_id=1,
            attendance_date=today,
            status="present",
        )

        with pytest.raises(InvalidDataError, match="cancelled"):
            await svc.mark_attendance(
                school_id=SCHOOL_ID, payload=payload, actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_awaited_once()
        mock_session.commit.assert_not_awaited()

    # ------------------------------------------------------------------
    # Schedule conflict raises InvalidDataError
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_create_schedule_conflict_raises(self, mock_session):
        svc = PucScheduleService(mock_session)
        svc.schedule_repo = AsyncMock()
        svc.offering_repo = AsyncMock()

        offering = make_offering(teacher_id=10)
        svc.offering_repo.get_by_id.return_value = offering

        # Conflict: same teacher at same slot
        conflicting = make_schedule(
            id=99, offering_id=2,
            offering=make_offering(id=2, teacher_id=10),
        )
        svc.schedule_repo.get_schedules_for_conflict_check.return_value = [conflicting]

        payload = ScheduleCreate(
            academic_year_id=ACADEMIC_YEAR_ID,
            offering_id=1,
            day_of_week=0,
            period_number=1,
        )

        with pytest.raises(InvalidDataError, match="conflict"):
            await svc.create_schedule(
                school_id=SCHOOL_ID, payload=payload, actor_id=ACTOR_ID,
            )

        mock_session.rollback.assert_awaited_once()
        mock_session.commit.assert_not_awaited()
