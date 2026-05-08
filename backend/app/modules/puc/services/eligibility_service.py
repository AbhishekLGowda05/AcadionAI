"""PUC Eligibility Service (Step 17).

Computes board exam eligibility per student per subject based on:
- 75% attendance rule (theory and practical separately)
- IA marks snapshot (frozen at computation time)
"""

from __future__ import annotations

import datetime as dt
import logging
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import InvalidDataError, ResourceNotFoundError
from app.modules.puc.repositories.attendance_repository import PucAttendanceRepository
from app.modules.puc.repositories.assessment_repository import PucAssessmentRepository
from app.modules.puc.repositories.combination_subject_repository import (
    PucCombinationSubjectRepository,
)
from app.modules.puc.repositories.eligibility_repository import PucEligibilityRepository
from app.modules.puc.repositories.ia_config_repository import PucIaConfigRepository
from app.modules.puc.repositories.student_subject_repository import (
    PucStudentSubjectRepository,
)
from app.modules.puc.schemas.assessment import EligibilitySnapshotResponse
from app.modules.puc.services.ia_service import _resolve_effective_configs, compute_weighted_ia_total

logger = logging.getLogger(__name__)

_ATTENDANCE_THRESHOLD = Decimal("75.00")


class PucEligibilityService:
    """Compute and persist eligibility snapshots.

    Transaction ownership: this service calls ``session.commit()`` on every
    successful mutation.
    """

    __slots__ = (
        "session",
        "eligibility_repo",
        "attendance_repo",
        "assessment_repo",
        "ia_config_repo",
        "student_subject_repo",
        "combo_subject_repo",
    )

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.eligibility_repo = PucEligibilityRepository(session)
        self.attendance_repo = PucAttendanceRepository(session)
        self.assessment_repo = PucAssessmentRepository(session)
        self.ia_config_repo = PucIaConfigRepository(session)
        self.student_subject_repo = PucStudentSubjectRepository(session)
        self.combo_subject_repo = PucCombinationSubjectRepository(session)

    # ------------------------------------------------------------------
    # Core computation
    # ------------------------------------------------------------------

    async def compute_eligibility(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        actor_id: UUID,
    ) -> EligibilitySnapshotResponse:
        """Compute and persist an eligibility snapshot for one student-subject."""
        snapshot_data = await self._compute_single_eligibility(
            school_id, student_id, subject_id, academic_year_id,
        )

        try:
            snapshot = await self.eligibility_repo.create(snapshot_data)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::EligibilityService::compute_eligibility failed "
                "school_id=%d student_id=%d subject_id=%d",
                school_id,
                student_id,
                subject_id,
            )
            raise

        return EligibilitySnapshotResponse.model_validate(snapshot)

    async def compute_all_for_student(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        actor_id: UUID,
    ) -> list[EligibilitySnapshotResponse]:
        """Compute eligibility for all of a student's enrolled subjects.

        Optimised: instead of calling _compute_single_eligibility per subject
        (which issues 5-6 queries each), all supporting data is pre-fetched in
        bulk and eligibility is computed in-memory per subject:

        Queries issued:
          1. get_student_subjects           — all enrollments
          2. get_by_combination             — all combo-subjects for has_practical
          3. get_attendance_summaries_batch — theory+practical in ONE GROUP BY
          4. get_configs_for_subjects_batch — all IA configs for all subjects
          5. get_all_student_ia_for_year    — all IA records for all subjects
          6. bulk_create_snapshots          — batch insert results
        """
        subjects = await self.student_subject_repo.get_student_subjects(
            student_id, academic_year_id, school_id,
        )
        if not subjects:
            return []

        subject_ids = [ss.subject_id for ss in subjects]

        # All subjects for one student belong to one combination.
        combination_id = subjects[0].combination_id

        # 1. Batch fetch combination-subject metadata (has_practical per subject).
        combo_subjects = await self.combo_subject_repo.get_by_combination(combination_id)
        practical_flag: dict[int, bool] = {
            cs.subject_id: cs.has_practical for cs in combo_subjects
        }

        # 2. Batch fetch attendance summaries for all subjects in ONE query.
        #    Returns {(subject_id, session_type): {total, attended, pct}}
        attendance_map = await self.attendance_repo.get_attendance_summaries_batch(
            student_id=student_id,
            subject_ids=subject_ids,
            academic_year_id=academic_year_id,
            school_id=school_id,
        )

        # 3. Batch fetch IA configs for all subjects in ONE query.
        raw_configs = await self.ia_config_repo.get_configs_for_subjects_batch(
            school_id, academic_year_id, subject_ids,
        )
        # Group by subject_id (None = global) and resolve per subject.
        from collections import defaultdict as _dd
        configs_by_subject: dict[int | None, list[Any]] = _dd(list)
        for cfg in raw_configs:
            configs_by_subject[cfg.subject_id].append(cfg)
        global_configs = configs_by_subject.get(None, [])

        def _effective_for_subject(sid: int) -> list[Any]:
            subject_specific = configs_by_subject.get(sid, [])
            return _resolve_effective_configs(global_configs + subject_specific)

        # 4. Batch fetch all IA records for all subjects in ONE query.
        all_ia_records = await self.assessment_repo.get_all_student_ia_for_year(
            student_id=student_id,
            academic_year_id=academic_year_id,
            school_id=school_id,
        )
        # Group by subject_id → {component_key: record}
        ia_by_subject: dict[int, dict[str, Any]] = {}
        for rec in all_ia_records:
            ia_by_subject.setdefault(rec.subject_id, {})[rec.component_key] = rec

        # 5. Compute eligibility for each subject in-memory.
        today = dt.date.today()
        snapshot_items: list[dict[str, Any]] = []

        for ss in subjects:
            sid = ss.subject_id
            has_practical = practical_flag.get(sid, False)

            # Attendance: theory
            theory_raw = attendance_map.get((sid, "theory"), {})
            total_theory = theory_raw.get("total_sessions", 0)
            attended_theory = theory_raw.get("attended_sessions", 0)
            theory_pct = Decimal(str(theory_raw.get("attendance_percentage", 0.0))).quantize(
                Decimal("0.01"),
            )

            # Attendance: practical (only if has_practical)
            total_practical: int | None = None
            attended_practical: int | None = None
            practical_pct: Decimal | None = None

            if has_practical:
                prac_raw = attendance_map.get((sid, "practical"), {})
                total_practical = prac_raw.get("total_sessions", 0)
                attended_practical = prac_raw.get("attended_sessions", 0)
                practical_pct = Decimal(
                    str(prac_raw.get("attendance_percentage", 0.0))
                ).quantize(Decimal("0.01"))

            # IA marks: weighted total from pre-fetched data.
            effective_configs = _effective_for_subject(sid)
            assessment_map_for_subject = ia_by_subject.get(sid, {})
            ia_total: Decimal | None = None
            if effective_configs:
                ia_total = Decimal("0.00")
                for cfg in effective_configs:
                    rec = assessment_map_for_subject.get(cfg.component_key)
                    if rec is not None and rec.marks_obtained is not None:
                        weighted = (rec.marks_obtained / rec.max_marks) * cfg.weightage
                        ia_total += weighted.quantize(Decimal("0.01"))

            # Determine eligibility.
            is_eligible = True
            reason: str | None = None

            if total_theory == 0:
                is_eligible = True
            elif theory_pct < _ATTENDANCE_THRESHOLD:
                is_eligible = False
                deficit = int(
                    (Decimal("0.75") * total_theory).to_integral_value() - attended_theory
                )
                reason = (
                    f"Theory attendance {theory_pct}% below 75% minimum "
                    f"({deficit} session(s) short)"
                )

            if is_eligible and has_practical and total_practical and total_practical > 0:
                if practical_pct is not None and practical_pct < _ATTENDANCE_THRESHOLD:
                    is_eligible = False
                    deficit = int(
                        (Decimal("0.75") * total_practical).to_integral_value()
                        - attended_practical  # type: ignore[operator]
                    )
                    reason = (
                        f"Practical attendance {practical_pct}% below 75% minimum "
                        f"({deficit} session(s) short)"
                    )

            snapshot_items.append({
                "school_id": school_id,
                "student_id": student_id,
                "academic_year_id": academic_year_id,
                "subject_id": sid,
                "snapshot_date": today,
                "total_theory_sessions": total_theory,
                "attended_theory_sessions": attended_theory,
                "theory_attendance_pct": theory_pct,
                "total_practical_sessions": total_practical,
                "attended_practical_sessions": attended_practical,
                "practical_attendance_pct": practical_pct,
                "ia_marks_frozen": ia_total,
                "computed_eligible": is_eligible,
                "ineligibility_reason": reason,
            })

        try:
            snapshots = await self.eligibility_repo.bulk_create_snapshots(snapshot_items)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::EligibilityService::compute_all_for_student failed "
                "school_id=%d student_id=%d",
                school_id,
                student_id,
            )
            raise

        return [EligibilitySnapshotResponse.model_validate(s) for s in snapshots]

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    async def get_latest_snapshot(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
    ) -> EligibilitySnapshotResponse:
        """Get the most recent eligibility snapshot for a student-subject."""
        snapshot = await self.eligibility_repo.get_latest_snapshot(
            student_id, subject_id, school_id,
        )
        if snapshot is None:
            raise ResourceNotFoundError(resource_type="PucEligibilitySnapshot")
        return EligibilitySnapshotResponse.model_validate(snapshot)

    async def get_student_eligibility(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
    ) -> list[EligibilitySnapshotResponse]:
        """Get all eligibility snapshots for a student in an academic year."""
        snapshots = await self.eligibility_repo.get_student_eligibility(
            student_id, academic_year_id, school_id,
        )
        return [EligibilitySnapshotResponse.model_validate(s) for s in snapshots]

    async def get_defaulters(
        self,
        school_id: int,
        academic_year_id: int,
        subject_id: int | None = None,
    ) -> list[EligibilitySnapshotResponse]:
        """Get latest ineligible snapshots (defaulters list)."""
        snapshots = await self.eligibility_repo.get_defaulters(
            school_id, academic_year_id, subject_id,
        )
        return [EligibilitySnapshotResponse.model_validate(s) for s in snapshots]

    # ------------------------------------------------------------------
    # Step 22: Snapshot management
    # ------------------------------------------------------------------

    async def capture_snapshot(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
        actor_id: UUID,
    ) -> EligibilitySnapshotResponse:
        """Create an immutable eligibility snapshot at current point in time.

        Delegates to compute_eligibility. Snapshot reflects computed state
        only at capture time — later changes do NOT retroactively modify it.
        """
        return await self.compute_eligibility(
            school_id, student_id, subject_id, academic_year_id, actor_id,
        )

    async def capture_snapshot_all(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        actor_id: UUID,
    ) -> list[EligibilitySnapshotResponse]:
        """Create immutable snapshots for all enrolled subjects."""
        return await self.compute_all_for_student(
            school_id, student_id, academic_year_id, actor_id,
        )

    async def list_snapshots(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
        subject_id: int | None = None,
    ) -> list[EligibilitySnapshotResponse]:
        """List eligibility snapshots with optional subject filter."""
        if subject_id is not None:
            snapshots = await self.eligibility_repo.get_snapshots_for_subject(
                student_id, subject_id, academic_year_id, school_id,
            )
        else:
            snapshots = await self.eligibility_repo.get_student_eligibility(
                student_id, academic_year_id, school_id,
            )
        return [EligibilitySnapshotResponse.model_validate(s) for s in snapshots]

    async def get_latest_snapshots_all_subjects(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
    ) -> list[EligibilitySnapshotResponse]:
        """Return the single most recent snapshot per subject for a student.

        Used by report card service to read eligibility without recomputing.
        """
        snapshots = await self.eligibility_repo.get_latest_per_subject(
            student_id, academic_year_id, school_id,
        )
        return [EligibilitySnapshotResponse.model_validate(s) for s in snapshots]

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    async def _compute_single_eligibility(
        self,
        school_id: int,
        student_id: int,
        subject_id: int,
        academic_year_id: int,
    ) -> dict[str, Any]:
        """Compute eligibility data for one student-subject. Returns dict for create."""
        # 1. Validate enrollment
        enrollment = await self.student_subject_repo.get_student_subject_by_key(
            school_id, student_id, academic_year_id, subject_id,
        )
        if enrollment is None or not enrollment.is_active:
            raise ResourceNotFoundError(
                resource_type="PucStudentSubject",
                details={
                    "student_id": student_id,
                    "subject_id": subject_id,
                    "academic_year_id": academic_year_id,
                },
            )

        # 2. Get combination-subject for has_practical flag
        combo_subject = await self.combo_subject_repo.get_by_combination_and_subject(
            enrollment.combination_id, subject_id,
        )
        has_practical = combo_subject.has_practical if combo_subject else False

        # 3. Compute theory attendance
        theory_summary = await self.attendance_repo.get_attendance_summary_by_session_type(
            student_id, subject_id, academic_year_id, school_id, "theory",
        )
        total_theory = theory_summary["total_sessions"]
        attended_theory = theory_summary["attended_sessions"]
        theory_pct = Decimal(str(theory_summary["attendance_percentage"])).quantize(
            Decimal("0.01"),
        )

        # 4. Compute practical attendance (only if has_practical)
        total_practical: int | None = None
        attended_practical: int | None = None
        practical_pct: Decimal | None = None

        if has_practical:
            prac_summary = await self.attendance_repo.get_attendance_summary_by_session_type(
                student_id, subject_id, academic_year_id, school_id, "practical",
            )
            total_practical = prac_summary["total_sessions"]
            attended_practical = prac_summary["attended_sessions"]
            practical_pct = Decimal(str(prac_summary["attendance_percentage"])).quantize(
                Decimal("0.01"),
            )

        # 5. Compute frozen IA marks
        ia_total = await compute_weighted_ia_total(
            self.ia_config_repo,
            self.assessment_repo,
            school_id,
            student_id,
            subject_id,
            academic_year_id,
        )

        # 6. Determine eligibility
        is_eligible = True
        reason: str | None = None

        if total_theory == 0:
            # Grace for newly enrolled — no sessions yet
            is_eligible = True
        elif theory_pct < _ATTENDANCE_THRESHOLD:
            is_eligible = False
            deficit = int(
                (Decimal("0.75") * total_theory).to_integral_value() - attended_theory
            )
            reason = (
                f"Theory attendance {theory_pct}% below 75% minimum "
                f"({deficit} session(s) short)"
            )

        if is_eligible and has_practical and total_practical and total_practical > 0:
            if practical_pct is not None and practical_pct < _ATTENDANCE_THRESHOLD:
                is_eligible = False
                deficit = int(
                    (Decimal("0.75") * total_practical).to_integral_value()
                    - attended_practical  # type: ignore[operator]
                )
                reason = (
                    f"Practical attendance {practical_pct}% below 75% minimum "
                    f"({deficit} session(s) short)"
                )

        # 7. Build snapshot data
        # Note: is_eligible is a generated column — must not be set on INSERT.
        return {
            "school_id": school_id,
            "student_id": student_id,
            "academic_year_id": academic_year_id,
            "subject_id": subject_id,
            "snapshot_date": dt.date.today(),
            "total_theory_sessions": total_theory,
            "attended_theory_sessions": attended_theory,
            "theory_attendance_pct": theory_pct,
            "total_practical_sessions": total_practical,
            "attended_practical_sessions": attended_practical,
            "practical_attendance_pct": practical_pct,
            "ia_marks_frozen": ia_total,
            "computed_eligible": is_eligible,
            "ineligibility_reason": reason,
        }

    # ------------------------------------------------------------------
    # Step 22+: Eligibility Override (Phase 1)
    # ------------------------------------------------------------------

    async def override_eligibility(
        self,
        school_id: int,
        snapshot_id: int,
        overridden_eligible: bool,
        override_reason: str,
        actor_id: UUID,
    ) -> EligibilitySnapshotResponse:
        """Admin/Principal override of computed eligibility.

        Sets overridden_eligible and override_reason on the snapshot.
        The generated column is_eligible resolves as
        COALESCE(overridden_eligible, computed_eligible) — the override takes
        precedence immediately without re-computing attendance.

        This does NOT block exam attempts; eligibility is informational.
        """
        logger.info(
            "PUC::EligibilityService::override_eligibility "
            "school_id=%d snapshot_id=%d override=%s actor=%s",
            school_id,
            snapshot_id,
            overridden_eligible,
            actor_id,
        )
        snapshot = await self.eligibility_repo.get(snapshot_id, school_id=school_id)
        if snapshot is None:
            raise ResourceNotFoundError(resource_type="PucEligibilitySnapshot")

        try:
            updated = await self.eligibility_repo.update(
                snapshot_id,
                {
                    "overridden_eligible": overridden_eligible,
                    "override_reason": override_reason,
                    "override_by": str(actor_id),
                },
                school_id=school_id,
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception(
                "PUC::EligibilityService::override_eligibility failed "
                "school_id=%d snapshot_id=%d",
                school_id,
                snapshot_id,
            )
            raise

        return EligibilitySnapshotResponse.model_validate(updated)


__all__ = ["PucEligibilityService"]
