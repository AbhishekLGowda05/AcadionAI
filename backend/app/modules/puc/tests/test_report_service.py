"""PUC Report Card Service — Unit Tests.

Tests all branches of PucReportCardService using a fully mocked AsyncSession.
Repos are replaced on the service instance after construction so __slots__
assignment works without subclassing.

Design contract:
  PucReportCardService is READ-ONLY — it NEVER calls session.commit().
  Every test in this file explicitly verifies that invariant.

Coverage:
    generate_subject_report  — pass, no exam attempt (fail), ineligible (fail)
    generate_student_report  — all pass, empty enrollment, overall fail (no attempt),
                               commit never called (explicit read-only test)
    generate_aggregate       — pass/fail counts, empty cohort
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from unittest.mock import AsyncMock

import pytest

from app.modules.puc.services.report_service import PucReportCardService

from .conftest import (
    ACADEMIC_YEAR_ID,
    SCHOOL_ID,
    STUDENT_ID,
    _Attr,
    make_board_exam_attempt,
    make_combination_subject,
    make_eligibility_snapshot,
    make_ia_config,
    make_internal_assessment,
    make_student_subject,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_service(mock_session) -> PucReportCardService:
    svc = PucReportCardService(mock_session)
    svc.exam_repo = AsyncMock()
    svc.assessment_repo = AsyncMock()
    svc.ia_config_repo = AsyncMock()
    svc.eligibility_repo = AsyncMock()
    svc.student_subject_repo = AsyncMock()
    svc.combo_subject_repo = AsyncMock()
    return svc


def _make_report_attempt(
    subject_id: int = 101,
    theory_marks: Decimal = Decimal("55"),
    total_marks: Decimal = Decimal("71"),
) -> _Attr:
    return make_board_exam_attempt(
        subject_id=subject_id,
        theory_marks=theory_marks,
        theory_max=Decimal("70"),
        ia_marks=Decimal("16"),
        ia_max=Decimal("20"),
        total_marks=total_marks,
        total_max=Decimal("90"),
        is_best_attempt=True,
        is_pass=True,
    )


# ---------------------------------------------------------------------------
# Test class
# ---------------------------------------------------------------------------


class TestPucReportCardService:

    # ------------------------------------------------------------------
    # generate_subject_report
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_generate_subject_report_pass(self, mock_session):
        """Student with a valid attempt and eligible snapshot receives a pass."""
        svc = _make_service(mock_session)

        svc.exam_repo.get_best_attempt_for_year = AsyncMock(
            return_value=_make_report_attempt(
                subject_id=101, theory_marks=Decimal("55"), total_marks=Decimal("71")
            )
        )
        svc.ia_config_repo.get_configs_for_subject_resolution = AsyncMock(
            return_value=[
                make_ia_config(
                    component_key="test_1",
                    max_marks=Decimal("25"),
                    weightage=Decimal("16"),
                )
            ]
        )
        svc.assessment_repo.get_student_ia = AsyncMock(
            return_value=[
                make_internal_assessment(
                    component_key="test_1",
                    max_marks=Decimal("25"),
                    marks_obtained=Decimal("20"),
                )
            ]
        )
        svc.eligibility_repo.get_latest_snapshot = AsyncMock(
            return_value=make_eligibility_snapshot(is_eligible=True)
        )

        result = await svc.generate_subject_report(
            SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID,
        )

        assert result.is_pass is True
        assert result.subject_id == 101
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_generate_subject_report_no_attempt_fails(self, mock_session):
        """Absence of a board exam attempt unconditionally fails the subject."""
        svc = _make_service(mock_session)

        svc.exam_repo.get_best_attempt_for_year = AsyncMock(return_value=None)
        svc.ia_config_repo.get_configs_for_subject_resolution = AsyncMock(return_value=[])
        svc.assessment_repo.get_student_ia = AsyncMock(return_value=[])
        svc.eligibility_repo.get_latest_snapshot = AsyncMock(return_value=None)

        result = await svc.generate_subject_report(
            SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID,
        )

        assert result.is_pass is False
        assert result.has_exam_attempt is False
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_generate_subject_report_ineligible_fails(self, mock_session):
        """Ineligible student fails even if exam attempt exists."""
        svc = _make_service(mock_session)

        svc.exam_repo.get_best_attempt_for_year = AsyncMock(
            return_value=_make_report_attempt(subject_id=101)
        )
        svc.ia_config_repo.get_configs_for_subject_resolution = AsyncMock(return_value=[])
        svc.assessment_repo.get_student_ia = AsyncMock(return_value=[])
        svc.eligibility_repo.get_latest_snapshot = AsyncMock(
            return_value=make_eligibility_snapshot(
                is_eligible=False,
                ineligibility_reason="Theory attendance below 75%",
            )
        )

        result = await svc.generate_subject_report(
            SCHOOL_ID, STUDENT_ID, 101, ACADEMIC_YEAR_ID,
        )

        assert result.is_pass is False
        assert result.is_eligible is False
        mock_session.commit.assert_not_awaited()

    # ------------------------------------------------------------------
    # generate_student_report
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_generate_student_report_success_all_pass(self, mock_session):
        """Full report card with one passing subject is assembled correctly."""
        svc = _make_service(mock_session)

        svc.student_subject_repo.get_student_subjects = AsyncMock(
            return_value=[make_student_subject(subject_id=101, combination_id=1)]
        )
        svc.exam_repo.get_best_attempts_batch = AsyncMock(
            return_value=[_make_report_attempt(subject_id=101)]
        )
        svc.ia_config_repo.get_configs_for_subjects_batch = AsyncMock(return_value=[])
        svc.assessment_repo.get_all_student_ia_for_year = AsyncMock(return_value=[])
        svc.eligibility_repo.get_latest_per_subject = AsyncMock(
            return_value=[make_eligibility_snapshot(subject_id=101, is_eligible=True)]
        )
        svc.combo_subject_repo.get_by_combination = AsyncMock(
            return_value=[make_combination_subject(subject_id=101)]
        )

        result = await svc.generate_student_report(
            SCHOOL_ID, STUDENT_ID, ACADEMIC_YEAR_ID, puc_year=1,
        )

        assert result.student_id == STUDENT_ID
        assert result.overall_pass is True
        assert len(result.subjects) == 1
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_generate_student_report_empty_enrollment_returns_empty(self, mock_session):
        """No enrollments returns an empty report card with overall_pass=False."""
        svc = _make_service(mock_session)

        svc.student_subject_repo.get_student_subjects = AsyncMock(return_value=[])

        result = await svc.generate_student_report(
            SCHOOL_ID, STUDENT_ID, ACADEMIC_YEAR_ID, puc_year=1,
        )

        assert len(result.subjects) == 0
        assert result.overall_pass is False
        assert result.overall_eligible is True
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_generate_student_report_overall_fail_one_subject_failed(self, mock_session):
        """When a student has no exam attempt for their subject, overall_pass is False."""
        svc = _make_service(mock_session)

        svc.student_subject_repo.get_student_subjects = AsyncMock(
            return_value=[make_student_subject(subject_id=101, combination_id=1)]
        )
        # No attempts for any subject
        svc.exam_repo.get_best_attempts_batch = AsyncMock(return_value=[])
        svc.ia_config_repo.get_configs_for_subjects_batch = AsyncMock(return_value=[])
        svc.assessment_repo.get_all_student_ia_for_year = AsyncMock(return_value=[])
        svc.eligibility_repo.get_latest_per_subject = AsyncMock(return_value=[])
        svc.combo_subject_repo.get_by_combination = AsyncMock(return_value=[])

        result = await svc.generate_student_report(
            SCHOOL_ID, STUDENT_ID, ACADEMIC_YEAR_ID, puc_year=1,
        )

        assert result.overall_pass is False
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_generate_student_report_commit_never_called(self, mock_session):
        """Explicit read-only contract: report service never commits or rolls back."""
        svc = _make_service(mock_session)

        svc.student_subject_repo.get_student_subjects = AsyncMock(return_value=[])

        await svc.generate_student_report(
            SCHOOL_ID, STUDENT_ID, ACADEMIC_YEAR_ID, puc_year=1,
        )

        mock_session.commit.assert_not_awaited()
        mock_session.rollback.assert_not_awaited()

    # ------------------------------------------------------------------
    # generate_aggregate
    # ------------------------------------------------------------------

    @pytest.mark.asyncio
    async def test_generate_aggregate_pass_fail_counts(self, mock_session):
        """Cohort of 2 students: 1 passes (has attempt), 1 fails (no attempt)."""
        svc = _make_service(mock_session)

        student_1, student_2 = 1, 2
        svc.student_subject_repo.get_all_students_for_year = AsyncMock(
            return_value=[student_1, student_2]
        )

        enrollment_s1 = make_student_subject(student_id=student_1, subject_id=101)
        enrollment_s2 = make_student_subject(student_id=student_2, subject_id=101)
        svc.student_subject_repo.get_enrollments_for_cohort = AsyncMock(
            return_value=[enrollment_s1, enrollment_s2]
        )

        # Only student 1 has a passing attempt
        svc.exam_repo.get_best_attempts_for_cohort = AsyncMock(
            return_value=[_make_report_attempt(subject_id=101)]
        )
        svc.ia_config_repo.get_configs_for_subjects_batch = AsyncMock(return_value=[])
        svc.assessment_repo.get_batch_students_all_ia = AsyncMock(return_value=[])
        svc.eligibility_repo.get_latest_per_subject_batch = AsyncMock(
            return_value=[
                make_eligibility_snapshot(student_id=student_1, subject_id=101, is_eligible=True),
                make_eligibility_snapshot(student_id=student_2, subject_id=101, is_eligible=True),
            ]
        )

        result = await svc.generate_aggregate(
            SCHOOL_ID, ACADEMIC_YEAR_ID, puc_year=1,
        )

        assert result.total_students == 2
        assert result.pass_count == 1
        assert result.fail_count == 1
        mock_session.commit.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_generate_aggregate_empty_returns_zeros(self, mock_session):
        """Empty cohort returns AggregateStats with all zero counts."""
        svc = _make_service(mock_session)

        svc.student_subject_repo.get_all_students_for_year = AsyncMock(return_value=[])

        result = await svc.generate_aggregate(SCHOOL_ID, ACADEMIC_YEAR_ID, puc_year=1)

        assert result.total_students == 0
        assert result.pass_count == 0
        assert result.fail_count == 0
        assert result.ineligible_count == 0
        mock_session.commit.assert_not_awaited()
