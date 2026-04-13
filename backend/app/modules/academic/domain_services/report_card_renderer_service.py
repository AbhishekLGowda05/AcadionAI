"""
ReportCardRendererService — Domain Service (Primary Orchestrator)

The top-level domain service.  Orchestrates all other services and
repositories to produce the complete structured data object for a
student's report card.

This service NEVER writes to the database.

Classification: **Read-only service** (NEVER commits).

Dependency order (acyclic):
  ReportCardRendererService
    → ClassAssessmentConfigService
    → SubjectExamComponentService
    → MarkAggregationService
    → FoundationalSkillEntryService
    → [many repositories directly]
"""

from __future__ import annotations

import datetime as dt
import time
from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from typing import TYPE_CHECKING, Any

from app.core.exceptions import InsufficientPermissionsError, ResourceNotFoundError
from app.core.logging import get_logger
from app.modules.academic.authorization import (
    assert_student_self_or_staff,
    is_privileged_academic_role,
    is_teacher_role,
)
from app.modules.academic.domain_services.class_assessment_config_service import (
    ClassAssessmentConfigService,
)
from app.modules.academic.domain_services.foundational_skill_entry_service import (
    FoundationalSkillEntryService,
)
from app.modules.academic.domain_services.mark_aggregation_service import (
    MarkAggregationService,
)
from app.modules.academic.domain_services.subject_exam_component_service import (
    SubjectExamComponentService,
)
from app.modules.academic.entity_services import (
    ClassEntityService,
    ClassSubjectEntityService,
    CoScholasticGradeEntityService,
    ExamEntityService,
    GradeDefinitionEntityService,
    MarkEntityService,
    ReportCardTemplateEntityService,
    StudentReportCardEntityService,
    SubjectEntityService,
)
from app.modules.academic.schemas import (
    CoScholasticEntry,
    ReportCardRemarks,
    SubjectExamComponentResponse,
)
from app.modules.academic.schemas.engine import (
    ComponentMarkResponse,
    ReportCardResponse,
    SubjectMarkResponse,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger(__name__)

_TWO_PLACES = Decimal("0.01")


class ReportCardRendererService:
    """
    Primary domain service — assembles complete report card data.

    Read-only.  Pure orchestration + computation.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

        # Domain services (share the same session)
        self._config_svc = ClassAssessmentConfigService(session)
        self._component_svc = SubjectExamComponentService(session)
        self._aggregation_svc = MarkAggregationService()
        self._skill_svc = FoundationalSkillEntryService(session)

        # Entity services (share the same session)
        self._marks_svc = MarkEntityService(session)
        self._exam_svc = ExamEntityService(session)
        self._class_svc = ClassEntityService(session)
        self._subject_svc = SubjectEntityService(session)
        self._grade_def_svc = GradeDefinitionEntityService(session)
        self._co_scholastic_svc = CoScholasticGradeEntityService(session)
        self._template_svc = ReportCardTemplateEntityService(session)
        self._src_svc = StudentReportCardEntityService(session)
        self._class_subject_svc = ClassSubjectEntityService(session)

    async def _resolve_template_meta(
        self,
        school_id: int,
        academic_year_id: int | None,
    ) -> tuple[int | None, bool]:
        if academic_year_id is None:
            return None, False
        try:
            t = await self._template_svc.get_default_template(
                school_id, academic_year_id=academic_year_id,
            )
            if t is None:
                return None, False
            return t.id, True
        except Exception as exc:
            logger.warning(
                "report_card_template_fallback school_id=%s year=%s err=%s",
                school_id,
                academic_year_id,
                exc,
            )
            return None, False

    # ==================================================================
    # Core method: generate report card data for a single student + exam
    # ==================================================================

    async def generate_report_card_data(
        self,
        school_id: int,
        student_id: int,
        exam_id: int,
        *,
        student_obj: Any | None = None,
        class_obj: Any | None = None,
        user_role: str | None = None,
        acting_student_id: int | None = None,
        acting_teacher_id: int | None = None,
    ) -> ReportCardResponse:
        """
        Assemble the complete report card data for a student.

        This method NEVER commits.  It is a pure read + computation operation.
        """
        t0 = time.perf_counter()
        logger.info(
            "report_card_start school_id=%s student_id=%s exam_id=%s",
            school_id, student_id, exam_id,
        )

        # ----------------------------------------------------------
        # Step 1: Resolve student + class context
        # ----------------------------------------------------------
        exam = await self._exam_svc.get_exam(exam_id, school_id)

        academic_year_id = exam.academic_year_id
        template_id, template_resolved = await self._resolve_template_meta(
            school_id, academic_year_id,
        )

        student_name = ""
        admission_number = None
        roll_number = None
        dob = None
        parent_name = None
        class_id = None
        class_name = ""
        section = None
        grade_level = None

        if student_obj is not None:
            student_name = getattr(student_obj, "full_name", "") or ""
            admission_number = getattr(student_obj, "admission_number", None)
            roll_number = getattr(student_obj, "roll_number", None)
            dob = getattr(student_obj, "date_of_birth", None)
            parent_name = getattr(student_obj, "father_name", None)
            class_id = getattr(student_obj, "class_id", None)

        if class_obj is not None:
            class_name = getattr(class_obj, "class_name", "") or ""
            section = getattr(class_obj, "section", None)
            grade_level = getattr(class_obj, "grade_level", None)
            class_id = class_id or getattr(class_obj, "class_id", None)

        # Fallback: try to get class info from exam class mappings
        if grade_level is None and class_id is not None:
            cls = await self._class_svc.get_class(class_id, school_id)
            class_name = cls.class_name or ""
            section = getattr(cls, "section", None)
            grade_level = getattr(cls, "grade_level", None)

        if user_role:
            assert_student_self_or_staff(
                role=user_role,
                target_student_id=student_id,
                acting_student_id=acting_student_id,
            )
            if (
                is_teacher_role(user_role)
                and not is_privileged_academic_role(user_role)
                and acting_teacher_id is not None
                and class_id is not None
            ):
                taught = await self._class_subject_svc.list_by_teacher(
                    acting_teacher_id, school_id,
                )
                allowed_classes = {x.class_id for x in taught}
                if class_id not in allowed_classes:
                    raise InsufficientPermissionsError(
                        "You are not assigned to this class.",
                    )

        # ----------------------------------------------------------
        # Step 2: Fetch assessment config
        # ----------------------------------------------------------
        config = None
        grading_mode = "MARKS"
        show_marks = True

        if grade_level is not None and academic_year_id is not None:
            try:
                config = await self._config_svc.get_config_for_grade(
                    school_id, academic_year_id, grade_level,
                )
                grading_mode = config.grading_mode
                show_marks = config.show_marks_to_parent
            except ResourceNotFoundError:
                logger.warning(
                    "No assessment config for grade=%s school=%s — using defaults",
                    grade_level, school_id,
                )

        # ----------------------------------------------------------
        # Step 3: Branch on assessment mode
        # ----------------------------------------------------------
        if grading_mode == "RUBRIC":
            return await self._render_rubric_card(
                school_id=school_id,
                student_id=student_id,
                exam_id=exam_id,
                exam=exam,
                student_name=student_name,
                admission_number=admission_number,
                roll_number=roll_number,
                dob=dob,
                parent_name=parent_name,
                class_id=class_id,
                class_name=class_name,
                section=section,
                grade_level=grade_level,
                academic_year_id=academic_year_id,
                template_id=template_id,
                template_resolved=template_resolved,
                t0=t0,
            )

        # ----------------------------------------------------------
        # Step 4: Fetch marks for this exam (all subjects, one query)
        # ----------------------------------------------------------
        all_marks = await self._marks_svc.list_by_student_exam(
            school_id, student_id, exam_id,
        )

        # Group marks by subject_id in memory
        marks_by_subject: dict[int, list[Any]] = defaultdict(list)
        for m in all_marks:
            marks_by_subject[m.subject_id].append(m)

        # ----------------------------------------------------------
        # Step 5: Enrich with component breakdown + grade resolution
        # ----------------------------------------------------------
        grade_defs: list[Any] = []
        raw_defs = await self._grade_def_svc.list_definitions(school_id)
        if config and config.grading_scale_id:
            grade_defs = [
                g for g in raw_defs
                if getattr(g, "scale_id", None) == config.grading_scale_id
            ]
            if not grade_defs:
                grade_defs = raw_defs
        else:
            grade_defs = raw_defs

        subjects: list[SubjectMarkResponse] = []
        grand_total_obtained = Decimal("0")
        grand_total_max = Decimal("0")
        any_incomplete = False

        subject_ids = sorted(marks_by_subject.keys())
        subject_rows = await self._subject_svc.list_by_ids(school_id, subject_ids)
        subject_name_map = {s.subject_id: s.subject_name for s in subject_rows}

        if grade_level is not None:
            await self._component_svc.prefetch_components_for_subjects(
                school_id,
                subject_ids,
                grade_level,
                exam_type_id=getattr(exam, "exam_type_id", None),
            )

        for subject_id in subject_ids:
            subject_marks = marks_by_subject[subject_id]
            subject_name = subject_name_map.get(subject_id) or f"Subject #{subject_id}"

            # Get components for this subject
            components: list[SubjectExamComponentResponse] = []
            exam_type_id = getattr(exam, "exam_type_id", None)
            if grade_level is not None:
                components = await self._component_svc.get_components_for_context(
                    school_id, subject_id, grade_level,
                    exam_type_id=exam_type_id,
                )

            total_max = SubjectExamComponentService.get_total_max_marks(components) if components else None

            # Aggregate
            agg = self._aggregation_svc.aggregate_subject_marks(
                marks=subject_marks,
                components=components,
                total_max_marks=total_max,
            )

            # Resolve grade
            grade_name = None
            grade_point_val = None
            if grade_defs and agg["percentage"] > 0:
                grade_info = self._aggregation_svc.resolve_grade(
                    agg["percentage"], grade_defs,
                )
                if grade_info:
                    grade_name = grade_info["grade_name"]
                    grade_point_val = grade_info["grade_point"]

            # Build component breakdown response
            comp_responses = [
                ComponentMarkResponse(
                    component_id=cb.get("component_id"),
                    component_name=cb["component_name"],
                    marks_obtained=cb["obtained"],
                    max_marks=cb["max_marks"],
                )
                for cb in agg["component_breakdown"]
            ]

            # Check absent status
            is_absent = all(
                getattr(m, "is_absent", False) for m in subject_marks
            )

            if not agg.get("is_complete", True):
                any_incomplete = True

            subjects.append(SubjectMarkResponse(
                subject_id=subject_id,
                subject_name=subject_name,
                components=sorted(
                    comp_responses,
                    key=lambda c: (c.component_name or "", c.component_id or 0),
                ),
                total_obtained=agg["total_obtained"],
                total_max=agg["total_max"],
                percentage=agg["percentage"],
                grade=grade_name,
                grade_point=grade_point_val,
                is_absent=is_absent,
            ))

            grand_total_obtained += agg["total_obtained"]
            grand_total_max += agg["total_max"]

        # Overall percentage
        overall_pct = None
        if grand_total_max > 0:
            overall_pct = (grand_total_obtained / grand_total_max * 100).quantize(
                _TWO_PLACES, rounding=ROUND_HALF_UP,
            )

        # Overall grade
        overall_grade = None
        overall_gp = None
        if grade_defs and overall_pct is not None:
            gi = self._aggregation_svc.resolve_grade(overall_pct, grade_defs)
            if gi:
                overall_grade = gi["grade_name"]
                overall_gp = gi["grade_point"]

        # ----------------------------------------------------------
        # Step 6: Co-scholastic grades
        # ----------------------------------------------------------
        co_scholastic: list[CoScholasticEntry] = []
        include_co_scholastic = config.include_co_scholastic if config else True
        if include_co_scholastic:
            co_grades = await self._co_scholastic_svc.list_by_student(
                school_id, student_id, exam_id=exam_id,
            )
            for cg in sorted(
                co_grades,
                key=lambda x: (getattr(x, "area_name", "") or "", x.area_id),
            ):
                co_scholastic.append(CoScholasticEntry(
                    area_id=cg.area_id,
                    area_name=getattr(cg, "area_name", ""),
                    grade_obtained=cg.grade_obtained,
                    remarks=cg.remarks,
                ))

        # ----------------------------------------------------------
        # Step 7: Remarks
        # ----------------------------------------------------------
        remarks_obj = None
        src = await self._src_svc.get_by_student_exam(school_id, student_id, exam_id)
        if src is not None:
            remarks_obj = ReportCardRemarks(
                class_teacher_remarks=getattr(src, "class_teacher_remarks", None),
                principal_remarks=getattr(src, "principal_remarks", None),
                promotion_status=getattr(src, "promotion_status", None),
                result=getattr(src, "result", None),
            )

        # ----------------------------------------------------------
        # Step 8: Apply display filters
        # ----------------------------------------------------------
        if not show_marks:
            # Strip raw marks, keep only grade information
            for s in subjects:
                s.total_obtained = None
                s.total_max = None
                for c in s.components:
                    c.marks_obtained = None

        show_rank = config.show_rank if config else False
        rank_in_class = None
        if show_rank:
            # Rank computation would use a pre-built ranklist (from MarkService)
            # For now, placeholder — the API layer can populate this
            pass

        # ----------------------------------------------------------
        # Step 9: Assemble and return
        # ----------------------------------------------------------
        subjects.sort(key=lambda s: (s.subject_name or "", s.subject_id))
        result_status = "incomplete" if (
            any_incomplete or not subjects
        ) else "complete"

        logger.info(
            "report_card_end school_id=%s student_id=%s exam_id=%s "
            "duration_ms=%s subjects=%s result_status=%s",
            school_id,
            student_id,
            exam_id,
            int((time.perf_counter() - t0) * 1000),
            len(subjects),
            result_status,
        )

        return ReportCardResponse(
            student_id=student_id,
            student_name=student_name,
            admission_number=admission_number,
            roll_number=roll_number,
            date_of_birth=dob,
            parent_name=parent_name,
            class_id=class_id or 0,
            class_name=class_name,
            section=section,
            grade_level=grade_level,
            exam_id=exam_id,
            exam_name=exam.exam_name,
            grading_mode=grading_mode,
            show_marks_to_parent=show_marks,
            subjects=subjects,
            total_marks_obtained=grand_total_obtained if show_marks else None,
            total_max_marks=grand_total_max if grand_total_max > 0 else None,
            percentage=overall_pct,
            overall_grade=overall_grade,
            grade_point=overall_gp,
            co_scholastic=co_scholastic,
            attendance=None,
            rank_in_class=rank_in_class,
            remarks=remarks_obj,
            generated_at=dt.datetime.now(dt.timezone.utc),
            response_version="1.0",
            result_status=result_status,
            template_id=template_id,
            template_resolved=template_resolved,
        )

    # ==================================================================
    # Batch: generate for entire class
    # ==================================================================

    async def generate_class_report_data(
        self,
        school_id: int,
        class_id: int,
        exam_id: int,
        students: list[Any],
    ) -> list[ReportCardResponse]:
        """
        Generate report card data for all students in a class.

        Batch operation.  Read-only — no commit.
        """
        cls = await self._class_svc.get_class(class_id, school_id)

        results: list[ReportCardResponse] = []
        for student in students:
            sid = getattr(student, "student_id", None) or student.get("student_id")
            card = await self.generate_report_card_data(
                school_id=school_id,
                student_id=sid,
                exam_id=exam_id,
                student_obj=student,
                class_obj=cls,
            )
            results.append(card)

        logger.info(
            "Generated %d report cards class_id=%s exam_id=%s school_id=%s",
            len(results), class_id, exam_id, school_id,
        )
        return results

    # ==================================================================
    # Private: render rubric-only card (pre-primary)
    # ==================================================================

    async def _render_rubric_card(
        self,
        school_id: int,
        student_id: int,
        exam_id: int,
        exam: Any,
        student_name: str,
        admission_number: str | None,
        roll_number: str | None,
        dob: Any,
        parent_name: str | None,
        class_id: int | None,
        class_name: str,
        section: str | None,
        grade_level: int | None,
        academic_year_id: int | None,
        template_id: int | None,
        template_resolved: bool,
        t0: float,
    ) -> ReportCardResponse:
        """Render a skill-based report card for pre-primary students."""
        await self._skill_svc.get_assessment_card_data(
            school_id, student_id, exam_id,
        )

        remarks_obj = None
        src = await self._src_svc.get_by_student_exam(school_id, student_id, exam_id)
        if src is not None:
            remarks_obj = ReportCardRemarks(
                class_teacher_remarks=getattr(src, "class_teacher_remarks", None),
                principal_remarks=getattr(src, "principal_remarks", None),
                promotion_status=getattr(src, "promotion_status", None),
                result=getattr(src, "result", None),
            )

        logger.info(
            "report_card_end school_id=%s student_id=%s exam_id=%s "
            "duration_ms=%s mode=RUBRIC",
            school_id,
            student_id,
            exam_id,
            int((time.perf_counter() - t0) * 1000),
        )

        return ReportCardResponse(
            student_id=student_id,
            student_name=student_name,
            admission_number=admission_number,
            roll_number=roll_number,
            date_of_birth=dob,
            parent_name=parent_name,
            class_id=class_id or 0,
            class_name=class_name,
            section=section,
            grade_level=grade_level,
            exam_id=exam_id,
            exam_name=exam.exam_name,
            grading_mode="RUBRIC",
            show_marks_to_parent=False,
            subjects=[],
            total_marks_obtained=None,
            total_max_marks=None,
            percentage=None,
            overall_grade=None,
            grade_point=None,
            co_scholastic=[],
            attendance=None,
            rank_in_class=None,
            remarks=remarks_obj,
            generated_at=dt.datetime.now(dt.timezone.utc),
            response_version="1.0",
            result_status="complete",
            template_id=template_id,
            template_resolved=template_resolved,
        )
