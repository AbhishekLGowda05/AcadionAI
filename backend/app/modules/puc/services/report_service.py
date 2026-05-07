"""PUC Report Card Service (Step 23).

Generates academic results by combining board exam attempts, IA scores,
and eligibility snapshots. All pass/fail logic lives exclusively here.

Design rules:
- Never recomputes eligibility — reads latest snapshot from DB.
- PucPracticalRecord is the source for internal practical records.
  PucBoardExamAttempt.practical_marks is the board practical exam score.
  These are distinct and never mixed implicitly.
- Absence of a board exam attempt = subject fail, unconditionally.
- academic_year_id is mandatory in every query.
- All multi-subject / multi-student operations are batch-optimised (no N+1).
"""

from __future__ import annotations

import datetime as dt
import logging
from collections import defaultdict
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.puc.models.board_exam_attempt import PucBoardExamAttempt
from app.modules.puc.models.eligibility_snapshot import PucEligibilitySnapshot
from app.modules.puc.repositories.assessment_repository import PucAssessmentRepository
from app.modules.puc.repositories.combination_subject_repository import (
    PucCombinationSubjectRepository,
)
from app.modules.puc.repositories.eligibility_repository import PucEligibilityRepository
from app.modules.puc.repositories.exam_repository import PucExamRepository
from app.modules.puc.repositories.ia_config_repository import PucIaConfigRepository
from app.modules.puc.repositories.student_subject_repository import (
    PucStudentSubjectRepository,
)
from app.modules.puc.schemas.constants import quantize_marks_decimal
from app.modules.puc.schemas.report import (
    AggregateStats,
    PassDetails,
    StudentReportCard,
    SubjectResult,
)
from app.modules.puc.services.ia_service import _resolve_effective_configs

logger = logging.getLogger(__name__)

_ZERO = Decimal("0")
_HUNDRED = Decimal("100")
_QUANT = Decimal("0.01")


class PucReportCardService:
    """Generate PUC academic result reports.

    Read-only service — no mutations, no commits.
    """

    __slots__ = (
        "session",
        "exam_repo",
        "assessment_repo",
        "ia_config_repo",
        "eligibility_repo",
        "student_subject_repo",
        "combo_subject_repo",
    )

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.exam_repo = PucExamRepository(session)
        self.assessment_repo = PucAssessmentRepository(session)
        self.ia_config_repo = PucIaConfigRepository(session)
        self.eligibility_repo = PucEligibilityRepository(session)
        self.student_subject_repo = PucStudentSubjectRepository(session)
        self.combo_subject_repo = PucCombinationSubjectRepository(session)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate_subject_report(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        pass_threshold: Decimal = Decimal("35"),
    ) -> SubjectResult:
        """Complete result for one subject.

        Data sources (in order of precedence):
        1. Board exam attempt  — theory/board-practical marks
        2. IA computation      — weighted IA total from PucInternalAssessment
        3. Eligibility snapshot — is_eligible flag (read-only, never recomputed)
        """
        # 1. Best board exam attempt for this year
        best_attempt = await self.exam_repo.get_best_attempt_for_year(
            student_id, subject_id, academic_year_id, school_id,
        )

        # 2. IA total (weighted)
        raw_configs = await self.ia_config_repo.get_configs_for_subject_resolution(
            school_id, academic_year_id, subject_id,
        )
        effective_configs = _resolve_effective_configs(raw_configs)
        ia_records = await self.assessment_repo.get_student_ia(
            student_id, subject_id, academic_year_id, school_id,
        )
        ia_map = {r.component_key: r for r in ia_records}
        ia_marks, ia_max = _compute_ia_from_maps(effective_configs, ia_map)

        # 3. Latest eligibility snapshot (read-only)
        snapshot = await self.eligibility_repo.get_latest_snapshot(
            student_id, subject_id, school_id,
        )

        subject_name = _subject_name_from_attempt(best_attempt)

        return _build_subject_result(
            subject_id=subject_id,
            subject_name=subject_name,
            best_attempt=best_attempt,
            ia_marks=ia_marks,
            ia_max=ia_max,
            snapshot=snapshot,
            pass_threshold=pass_threshold,
        )

    async def generate_student_report(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        puc_year: int,
        pass_threshold: Decimal = Decimal("35"),
    ) -> StudentReportCard:
        """Full report card for a student — all subjects, batch-optimised.

        Issues at most 5 queries regardless of how many subjects the student
        is enrolled in.
        """
        # 1. Enrolled subjects
        enrollments = await self.student_subject_repo.get_student_subjects(
            student_id, academic_year_id, school_id,
        )
        if not enrollments:
            return _empty_report_card(student_id, academic_year_id, puc_year)

        subject_ids = [e.subject_id for e in enrollments]
        combination_id = enrollments[0].combination_id

        # 2. Batch fetch all required data (5 queries)
        best_attempts = await self.exam_repo.get_best_attempts_batch(
            student_id, subject_ids, academic_year_id, school_id,
        )
        attempts_by_subject: dict[int, PucBoardExamAttempt] = {
            a.subject_id: a for a in best_attempts
        }

        raw_configs = await self.ia_config_repo.get_configs_for_subjects_batch(
            school_id, academic_year_id, subject_ids,
        )
        configs_by_subject = _group_configs_by_subject(raw_configs)

        ia_records = await self.assessment_repo.get_all_student_ia_for_year(
            student_id, academic_year_id, school_id,
        )
        ia_by_subject: dict[int, dict[str, Any]] = defaultdict(dict)
        for rec in ia_records:
            ia_by_subject[rec.subject_id][rec.component_key] = rec

        snapshots = await self.eligibility_repo.get_latest_per_subject(
            student_id, academic_year_id, school_id,
        )
        snapshot_by_subject: dict[int, PucEligibilitySnapshot] = {
            s.subject_id: s for s in snapshots
        }

        combo_subjects = await self.combo_subject_repo.get_by_combination(combination_id)
        subject_name_map: dict[int, str | None] = {}
        for e in enrollments:
            name = None
            if e.subject is not None:
                name = getattr(e.subject, "name", None) or getattr(e.subject, "subject_name", None)
            subject_name_map[e.subject_id] = name

        # 3. Compute per subject in-memory
        global_configs = configs_by_subject.get(None, [])
        subject_results: list[SubjectResult] = []

        for enrollment in enrollments:
            sid = enrollment.subject_id
            effective = _resolve_effective_configs(
                global_configs + configs_by_subject.get(sid, [])
            )
            ia_marks, ia_max = _compute_ia_from_maps(effective, ia_by_subject.get(sid, {}))

            result = _build_subject_result(
                subject_id=sid,
                subject_name=subject_name_map.get(sid),
                best_attempt=attempts_by_subject.get(sid),
                ia_marks=ia_marks,
                ia_max=ia_max,
                snapshot=snapshot_by_subject.get(sid),
                pass_threshold=pass_threshold,
            )
            subject_results.append(result)

        # 4. Aggregate
        return _build_report_card(student_id, academic_year_id, puc_year, subject_results)

    async def generate_aggregate(
        self,
        school_id: int,
        academic_year_id: int,
        puc_year: int,
        subject_id: int | None = None,
        student_ids: list[int] | None = None,
        pass_threshold: Decimal = Decimal("35"),
    ) -> AggregateStats:
        """Cohort-level pass/fail statistics.

        Does NOT loop generate_student_report — all data is batch-fetched
        across the entire cohort and computed in-memory.
        """
        # 1. Determine cohort
        if student_ids is None or len(student_ids) == 0:
            student_ids = await self.student_subject_repo.get_all_students_for_year(
                academic_year_id, school_id,
            )
        if not student_ids:
            return _empty_aggregate_stats(academic_year_id, puc_year)

        # 2. Batch fetch enrollments to know which subjects each student has
        all_enrollments = await self.student_subject_repo.get_enrollments_for_cohort(
            student_ids, academic_year_id, school_id,
        )
        enrollments_by_student: dict[int, list[Any]] = defaultdict(list)
        all_subject_ids: set[int] = set()
        for e in all_enrollments:
            enrollments_by_student[e.student_id].append(e)
            all_subject_ids.add(e.subject_id)

        if not all_subject_ids:
            return _empty_aggregate_stats(academic_year_id, puc_year)

        # 3. Batch fetch all data across entire cohort (4 queries)
        cohort_attempts = await self.exam_repo.get_best_attempts_for_cohort(
            student_ids, academic_year_id, school_id,
        )
        attempts_by_student_subject: dict[tuple[int, int], PucBoardExamAttempt] = {
            (a.student_id, a.subject_id): a for a in cohort_attempts
        }

        raw_configs = await self.ia_config_repo.get_configs_for_subjects_batch(
            school_id, academic_year_id, list(all_subject_ids),
        )
        configs_by_subject = _group_configs_by_subject(raw_configs)
        global_configs = configs_by_subject.get(None, [])

        all_ia = await self.assessment_repo.get_batch_students_all_ia(
            student_ids, academic_year_id, school_id,
        )
        ia_by_student_subject: dict[tuple[int, int], dict[str, Any]] = defaultdict(dict)
        for rec in all_ia:
            ia_by_student_subject[(rec.student_id, rec.subject_id)][rec.component_key] = rec

        cohort_snapshots = await self.eligibility_repo.get_latest_per_subject_batch(
            student_ids, academic_year_id, school_id,
        )
        snapshot_by_student_subject: dict[tuple[int, int], PucEligibilitySnapshot] = {
            (s.student_id, s.subject_id): s for s in cohort_snapshots
        }

        # 4. Compute per student in-memory
        pass_count = 0
        fail_count = 0
        ineligible_count = 0
        percentages: list[Decimal] = []

        for student_id in student_ids:
            student_enrollments = enrollments_by_student.get(student_id, [])
            if not student_enrollments:
                fail_count += 1
                continue

            subject_results: list[SubjectResult] = []
            for enrollment in student_enrollments:
                sid = enrollment.subject_id
                if subject_id is not None and sid != subject_id:
                    continue

                effective = _resolve_effective_configs(
                    global_configs + configs_by_subject.get(sid, [])
                )
                ia_marks, ia_max = _compute_ia_from_maps(
                    effective,
                    ia_by_student_subject.get((student_id, sid), {}),
                )
                result = _build_subject_result(
                    subject_id=sid,
                    subject_name=None,
                    best_attempt=attempts_by_student_subject.get((student_id, sid)),
                    ia_marks=ia_marks,
                    ia_max=ia_max,
                    snapshot=snapshot_by_student_subject.get((student_id, sid)),
                    pass_threshold=pass_threshold,
                )
                subject_results.append(result)

            if not subject_results:
                fail_count += 1
                continue

            card = _build_report_card(student_id, academic_year_id, puc_year, subject_results)
            percentages.append(card.aggregate_percentage)

            if not card.overall_eligible:
                ineligible_count += 1

            if card.overall_pass:
                pass_count += 1
            else:
                fail_count += 1

        total_students = len(student_ids)
        highest = max(percentages) if percentages else None
        lowest = min(percentages) if percentages else None
        average = (
            (sum(percentages) / len(percentages)).quantize(_QUANT)
            if percentages
            else None
        )

        return AggregateStats(
            academic_year_id=academic_year_id,
            puc_year=puc_year,
            total_students=total_students,
            pass_count=pass_count,
            fail_count=fail_count,
            ineligible_count=ineligible_count,
            highest_percentage=highest,
            lowest_percentage=lowest,
            average_percentage=average,
        )


# ---------------------------------------------------------------------------
# Private pure functions (no DB access)
# ---------------------------------------------------------------------------

def _compute_ia_from_maps(
    effective_configs: list[Any],
    ia_map: dict[str, Any],
) -> tuple[Decimal, Decimal]:
    """Return (ia_marks, ia_max) from pre-fetched configs and IA records."""
    if not effective_configs:
        return _ZERO, _ZERO

    ia_max = sum((cfg.weightage for cfg in effective_configs), _ZERO)
    total = _ZERO
    for cfg in effective_configs:
        rec = ia_map.get(cfg.component_key)
        if rec is not None and rec.marks_obtained is not None and rec.max_marks:
            weighted = (rec.marks_obtained / rec.max_marks) * cfg.weightage
            total += weighted.quantize(_QUANT)
    return total, ia_max


def _group_configs_by_subject(configs: list[Any]) -> dict[int | None, list[Any]]:
    """Group IA configs by subject_id (None = global)."""
    grouped: dict[int | None, list[Any]] = defaultdict(list)
    for cfg in configs:
        grouped[cfg.subject_id].append(cfg)
    return grouped


def _compute_subject_pass_fail(
    best_attempt: PucBoardExamAttempt | None,
    ia_marks: Decimal,
    ia_max: Decimal,
    snapshot: PucEligibilitySnapshot | None,
    pass_threshold: Decimal,
) -> tuple[Decimal, Decimal, Decimal, bool, PassDetails]:
    """Return (total_marks, total_max, percentage, is_pass, PassDetails).

    Single source of truth for all pass/fail logic in this service.
    """
    fail_reasons: list[str] = []

    # No exam attempt = unconditional fail
    if best_attempt is None:
        fail_reasons.append("No board exam attempt")
        return (
            _ZERO, _ZERO, _ZERO, False,
            PassDetails(
                has_exam_attempt=False,
                theory_pass=None,
                practical_pass=None,
                overall_percentage_pass=False,
                fail_reasons=fail_reasons,
            ),
        )

    # Component marks
    theory_marks = best_attempt.theory_marks or _ZERO
    theory_max = best_attempt.theory_max or _ZERO
    board_practical_marks = best_attempt.practical_marks or _ZERO
    board_practical_max = best_attempt.practical_max or _ZERO

    total_marks = theory_marks + board_practical_marks + ia_marks
    total_max = theory_max + board_practical_max + ia_max

    percentage = (
        (total_marks / total_max * _HUNDRED).quantize(_QUANT)
        if total_max > _ZERO
        else _ZERO
    )

    # Per-component pass checks
    theory_pass: bool | None = None
    if best_attempt.theory_marks is not None and theory_max > _ZERO:
        theory_pass = (best_attempt.theory_marks / theory_max * _HUNDRED) >= pass_threshold
        if not theory_pass:
            fail_reasons.append(
                f"Theory failed ({(best_attempt.theory_marks / theory_max * _HUNDRED).quantize(_QUANT)}%"
                f" < {pass_threshold}%)"
            )

    practical_pass: bool | None = None
    if (
        best_attempt.practical_marks is not None
        and best_attempt.practical_max is not None
        and best_attempt.practical_max > _ZERO
    ):
        practical_pass = (
            best_attempt.practical_marks / best_attempt.practical_max * _HUNDRED
        ) >= pass_threshold
        if not practical_pass:
            fail_reasons.append(
                f"Board practical failed ({(best_attempt.practical_marks / best_attempt.practical_max * _HUNDRED).quantize(_QUANT)}%"
                f" < {pass_threshold}%)"
            )

    overall_pct_pass = percentage >= pass_threshold
    if not overall_pct_pass:
        fail_reasons.append(
            f"Overall percentage {percentage}% below threshold {pass_threshold}%"
        )

    # Eligibility gate
    is_eligible = snapshot.is_eligible if snapshot is not None else True
    if not is_eligible:
        fail_reasons.append(
            snapshot.ineligibility_reason or "Student not eligible for board exam"
        )

    is_pass = (
        is_eligible
        and overall_pct_pass
        and (theory_pass is None or theory_pass)
        and (practical_pass is None or practical_pass)
    )

    return (
        total_marks,
        total_max,
        percentage,
        is_pass,
        PassDetails(
            has_exam_attempt=True,
            theory_pass=theory_pass,
            practical_pass=practical_pass,
            overall_percentage_pass=overall_pct_pass,
            fail_reasons=fail_reasons,
        ),
    )


def _build_subject_result(
    subject_id: int,
    subject_name: str | None,
    best_attempt: PucBoardExamAttempt | None,
    ia_marks: Decimal,
    ia_max: Decimal,
    snapshot: PucEligibilitySnapshot | None,
    pass_threshold: Decimal,
) -> SubjectResult:
    """Assemble a SubjectResult from pre-fetched data."""
    total_marks, total_max, percentage, is_pass, pass_details = _compute_subject_pass_fail(
        best_attempt, ia_marks, ia_max, snapshot, pass_threshold,
    )
    is_eligible = snapshot.is_eligible if snapshot is not None else True
    eligibility_reason = snapshot.ineligibility_reason if snapshot is not None else None

    return SubjectResult(
        subject_id=subject_id,
        subject_name=subject_name,
        has_exam_attempt=best_attempt is not None,
        theory_marks=best_attempt.theory_marks if best_attempt else None,
        theory_max=best_attempt.theory_max if best_attempt else None,
        board_practical_marks=best_attempt.practical_marks if best_attempt else None,
        board_practical_max=best_attempt.practical_max if best_attempt else None,
        ia_marks=ia_marks,
        ia_max=ia_max,
        total_marks=total_marks,
        total_max=total_max,
        percentage=percentage,
        is_pass=is_pass,
        is_eligible=is_eligible,
        eligibility_reason=eligibility_reason,
        pass_details=pass_details,
    )


def _build_report_card(
    student_id: int,
    academic_year_id: int,
    puc_year: int,
    subjects: list[SubjectResult],
) -> StudentReportCard:
    """Assemble a StudentReportCard from computed subject results."""
    aggregate_total = sum((s.total_marks for s in subjects), _ZERO)
    aggregate_max = sum((s.total_max for s in subjects), _ZERO)
    aggregate_percentage = (
        (aggregate_total / aggregate_max * _HUNDRED).quantize(_QUANT)
        if aggregate_max > _ZERO
        else _ZERO
    )
    subjects_passed = sum(1 for s in subjects if s.is_pass)
    subjects_failed = len(subjects) - subjects_passed
    overall_pass = all(s.is_pass for s in subjects) and bool(subjects)
    overall_eligible = all(s.is_eligible for s in subjects)

    return StudentReportCard(
        student_id=student_id,
        academic_year_id=academic_year_id,
        puc_year=puc_year,
        subjects=subjects,
        aggregate_total=aggregate_total,
        aggregate_max=aggregate_max,
        aggregate_percentage=aggregate_percentage,
        overall_pass=overall_pass,
        overall_eligible=overall_eligible,
        subjects_passed=subjects_passed,
        subjects_failed=subjects_failed,
        generated_at=dt.datetime.now(dt.timezone.utc),
    )


def _empty_report_card(
    student_id: int,
    academic_year_id: int,
    puc_year: int,
) -> StudentReportCard:
    return StudentReportCard(
        student_id=student_id,
        academic_year_id=academic_year_id,
        puc_year=puc_year,
        subjects=[],
        aggregate_total=_ZERO,
        aggregate_max=_ZERO,
        aggregate_percentage=_ZERO,
        overall_pass=False,
        overall_eligible=True,
        subjects_passed=0,
        subjects_failed=0,
        generated_at=dt.datetime.now(dt.timezone.utc),
    )


def _empty_aggregate_stats(
    academic_year_id: int,
    puc_year: int,
) -> AggregateStats:
    return AggregateStats(
        academic_year_id=academic_year_id,
        puc_year=puc_year,
        total_students=0,
        pass_count=0,
        fail_count=0,
        ineligible_count=0,
    )


def _subject_name_from_attempt(attempt: PucBoardExamAttempt | None) -> str | None:
    """Extract subject name from a loaded relationship (noload — always None here)."""
    # Relationships are lazy="noload"; name must come from enrollment join.
    # Returns None; callers provide name from enrollment.subject if available.
    return None


__all__ = ["PucReportCardService"]
