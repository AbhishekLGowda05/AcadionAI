"""
Academic module entity services.

These are thin wrappers around repositories for domain services to depend on,
enforcing strict layering: Domain Service → Entity Service → Repository.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from app.core.exceptions import ResourceNotFoundError
from app.modules.academic.repositories import (
    AssessmentPlanAssignmentRepository,
    ClassAssessmentConfigRepository,
    ClassRepository,
    ClassSubjectRepository,
    CoScholasticGradeRepository,
    ExamRepository,
    ExamSubjectScopeRepository,
    ExamTypeRepository,
    FoundationalSkillEntryRepository,
    GradingScaleRepository,
    GradeDefinitionRepository,
    MarkRepository,
    ReportCardTemplateRepository,
    StudentReportCardRepository,
    SubjectExamComponentRepository,
    SubjectRepository,
)
from app.modules.academic.schemas import (
    AssessmentPlanAssignmentResponse,
    ClassAssessmentConfigCreate,
    ClassAssessmentConfigResponse,
    ClassResponse,
    ClassSubjectResponse,
    CoScholasticGradeResponse,
    ExamResponse,
    ExamSubjectScopeResponse,
    ExamTypeResponse,
    FoundationalSkillEntryResponse,
    GradeDefinitionResponse,
    GradingScaleResponse,
    MarkResponse,
    ReportCardTemplateResponse,
    StudentReportCardResponse,
    SubjectResponse,
    SubjectExamComponentCreate,
    SubjectExamComponentResponse,
)

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession


class ExamEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = ExamRepository(session)

    async def get_exam(self, exam_id: int, school_id: int) -> ExamResponse:
        obj = await self._repo.get_exam(exam_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(resource_type="Exam", resource_id=str(exam_id))
        return ExamResponse.model_validate(obj)


class ExamTypeEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = ExamTypeRepository(session)

    async def list_exam_types(self, school_id: int, *, limit: int = 200) -> list[ExamTypeResponse]:
        rows = await self._repo.list_exam_types(school_id, limit=limit)
        return [ExamTypeResponse.model_validate(r) for r in rows]

    async def get_exam_type(self, exam_type_id: int, school_id: int) -> ExamTypeResponse:
        obj = await self._repo.get_exam_type(exam_type_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(
                resource_type="ExamType",
                resource_id=str(exam_type_id),
            )
        return ExamTypeResponse.model_validate(obj)

    async def create_exam_type(self, school_id: int, data: dict[str, Any]) -> ExamTypeResponse:
        obj = await self._repo.create_exam_type(school_id, data)
        return ExamTypeResponse.model_validate(obj)


class AssessmentPlanAssignmentEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = AssessmentPlanAssignmentRepository(session)

    async def get_active_plan(
        self, school_id: int, academic_year_id: int,
    ) -> AssessmentPlanAssignmentResponse | None:
        obj = await self._repo.get_active_plan(school_id, academic_year_id)
        if obj is None:
            return None
        return AssessmentPlanAssignmentResponse.model_validate(obj)

    async def create_assignment(
        self, school_id: int, data: dict[str, Any],
    ) -> AssessmentPlanAssignmentResponse:
        obj = await self._repo.create_assignment(school_id, data)
        return AssessmentPlanAssignmentResponse.model_validate(obj)

    async def deactivate_plan(self, school_id: int, academic_year_id: int) -> bool:
        return await self._repo.deactivate_plan(school_id, academic_year_id)


class ClassAssessmentConfigEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = ClassAssessmentConfigRepository(session)

    async def get_configs_for_grade(
        self, school_id: int, academic_year_id: int, grade_level: int,
    ) -> list[ClassAssessmentConfigResponse]:
        rows = await self._repo.get_configs_for_grade(
            school_id, academic_year_id, grade_level,
        )
        return [ClassAssessmentConfigResponse.model_validate(r) for r in rows]

    async def get_config_by_full_scope(
        self,
        school_id: int,
        academic_year_id: int,
        grade_level: int,
        *,
        class_id: int | None = None,
        subject_id: int | None = None,
        exam_type_id: int | None = None,
    ) -> list[ClassAssessmentConfigResponse]:
        rows = await self._repo.get_config_by_full_scope(
            school_id,
            academic_year_id,
            grade_level,
            class_id=class_id,
            subject_id=subject_id,
            exam_type_id=exam_type_id,
        )
        return [ClassAssessmentConfigResponse.model_validate(r) for r in rows]

    async def list_configs(
        self,
        school_id: int,
        academic_year_id: int,
        *,
        grading_mode: str | None = None,
        is_active: bool | None = True,
        limit: int = 100,
        offset: int = 0,
    ) -> list[ClassAssessmentConfigResponse]:
        rows = await self._repo.list_configs(
            school_id,
            academic_year_id,
            grading_mode=grading_mode,
            is_active=is_active,
            limit=limit,
            offset=offset,
        )
        return [ClassAssessmentConfigResponse.model_validate(r) for r in rows]

    async def list_configs_by_grade_range(
        self,
        school_id: int,
        academic_year_id: int,
        grade_level_min: int,
        grade_level_max: int,
    ) -> list[ClassAssessmentConfigResponse]:
        rows = await self._repo.list_configs_by_grade_range(
            school_id, academic_year_id, grade_level_min, grade_level_max,
        )
        return [ClassAssessmentConfigResponse.model_validate(r) for r in rows]

    async def create_config(
        self,
        school_id: int,
        data: ClassAssessmentConfigCreate | dict[str, Any],
    ) -> ClassAssessmentConfigResponse:
        payload = data.model_dump(exclude_unset=False) if hasattr(data, "model_dump") else data
        obj = await self._repo.create_config(school_id, payload)
        return ClassAssessmentConfigResponse.model_validate(obj)

    async def get_config(self, config_id: int, school_id: int) -> ClassAssessmentConfigResponse | None:
        obj = await self._repo.get_config(config_id, school_id)
        if obj is None:
            return None
        return ClassAssessmentConfigResponse.model_validate(obj)

    async def update_config(
        self, config_id: int, school_id: int, updates: dict[str, Any],
    ) -> ClassAssessmentConfigResponse | None:
        obj = await self._repo.update_config(config_id, school_id, updates)
        if obj is None:
            return None
        return ClassAssessmentConfigResponse.model_validate(obj)

    async def delete_config(self, config_id: int, school_id: int) -> bool:
        return await self._repo.delete_config(config_id, school_id)


class SubjectExamComponentEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = SubjectExamComponentRepository(session)

    async def get_components_by_subject_and_exam_type(
        self,
        school_id: int,
        subject_id: int,
        exam_type_id: int,
        *,
        grade_level: int,
    ) -> list[SubjectExamComponentResponse]:
        rows = await self._repo.get_components_by_subject_and_exam_type(
            school_id, subject_id, exam_type_id, grade_level=grade_level,
        )
        return [SubjectExamComponentResponse.model_validate(r) for r in rows]

    async def list_components_for_subjects_exam_type(
        self,
        school_id: int,
        subject_ids: list[int],
        exam_type_id: int,
        *,
        grade_level: int,
    ) -> list[SubjectExamComponentResponse]:
        rows = await self._repo.list_components_for_subjects_exam_type(
            school_id, subject_ids, exam_type_id, grade_level=grade_level,
        )
        return [SubjectExamComponentResponse.model_validate(r) for r in rows]

    async def get_default_components_for_subject(
        self,
        school_id: int,
        subject_id: int,
        *,
        grade_level: int,
    ) -> list[SubjectExamComponentResponse]:
        rows = await self._repo.get_default_components_for_subject(
            school_id, subject_id, grade_level=grade_level,
        )
        return [SubjectExamComponentResponse.model_validate(r) for r in rows]

    async def list_default_components_for_subjects(
        self,
        school_id: int,
        subject_ids: list[int],
        *,
        grade_level: int,
    ) -> list[SubjectExamComponentResponse]:
        rows = await self._repo.list_default_components_for_subjects(
            school_id, subject_ids, grade_level=grade_level,
        )
        return [SubjectExamComponentResponse.model_validate(r) for r in rows]

    async def list_components_by_subject(
        self,
        school_id: int,
        subject_id: int,
        *,
        is_active: bool | None = True,
        limit: int = 100,
        offset: int = 0,
    ) -> list[SubjectExamComponentResponse]:
        rows = await self._repo.list_components_by_subject(
            school_id,
            subject_id,
            is_active=is_active,
            limit=limit,
            offset=offset,
        )
        return [SubjectExamComponentResponse.model_validate(r) for r in rows]

    async def bulk_create_components(
        self,
        school_id: int,
        to_create: list[dict[str, Any]],
    ) -> list[SubjectExamComponentResponse]:
        rows = await self._repo.bulk_create_components(school_id, to_create)
        return [SubjectExamComponentResponse.model_validate(r) for r in rows]

    async def create_component(
        self, school_id: int, data: SubjectExamComponentCreate,
    ) -> SubjectExamComponentResponse:
        obj = await self._repo.create_component(
            school_id, data.model_dump(exclude_unset=False),
        )
        return SubjectExamComponentResponse.model_validate(obj)

    async def get_component(self, component_id: int, school_id: int) -> SubjectExamComponentResponse | None:
        obj = await self._repo.get_component(component_id, school_id)
        if obj is None:
            return None
        return SubjectExamComponentResponse.model_validate(obj)

    async def update_component(
        self, component_id: int, school_id: int, updates: dict[str, Any],
    ) -> SubjectExamComponentResponse | None:
        obj = await self._repo.update_component(component_id, school_id, updates)
        if obj is None:
            return None
        return SubjectExamComponentResponse.model_validate(obj)

    async def delete_component(self, component_id: int, school_id: int) -> bool:
        return await self._repo.delete_component(component_id, school_id)


class ExamSubjectScopeEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = ExamSubjectScopeRepository(session)

    async def list_scopes_for_exam_classes(
        self,
        school_id: int,
        exam_id: int,
        class_ids: list[int],
    ) -> list[ExamSubjectScopeResponse]:
        rows = await self._repo.list_scopes_for_exam_classes(
            school_id, exam_id, class_ids,
        )
        return [ExamSubjectScopeResponse.model_validate(r) for r in rows]

    async def get_subjects_for_exam_class(
        self, school_id: int, exam_id: int, class_id: int,
    ) -> list[ExamSubjectScopeResponse]:
        rows = await self._repo.get_subjects_for_exam_class(
            school_id, exam_id, class_id,
        )
        return [ExamSubjectScopeResponse.model_validate(r) for r in rows]

    async def get_specific_scope(
        self,
        school_id: int,
        exam_id: int,
        class_id: int,
        subject_id: int,
    ) -> ExamSubjectScopeResponse | None:
        obj = await self._repo.get_specific_scope(
            school_id, exam_id, class_id, subject_id,
        )
        if obj is None:
            return None
        return ExamSubjectScopeResponse.model_validate(obj)

    async def bulk_create_scopes(
        self,
        school_id: int,
        scopes: list[dict[str, Any]],
    ) -> list[ExamSubjectScopeResponse]:
        rows = await self._repo.bulk_create_scopes(school_id, scopes)
        return [ExamSubjectScopeResponse.model_validate(r) for r in rows]

    async def update_scope(
        self, scope_id: int, school_id: int, updates: dict[str, Any],
    ) -> ExamSubjectScopeResponse | None:
        obj = await self._repo.update_scope(scope_id, school_id, updates)
        if obj is None:
            return None
        return ExamSubjectScopeResponse.model_validate(obj)


class ClassSubjectEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = ClassSubjectRepository(session)

    async def list_by_classes(self, class_ids: list[int], school_id: int) -> list[ClassSubjectResponse]:
        rows = await self._repo.list_by_classes(class_ids, school_id=school_id)
        return [ClassSubjectResponse.model_validate(r) for r in rows]

    async def list_by_teacher(self, teacher_id: int, school_id: int) -> list[ClassSubjectResponse]:
        rows = await self._repo.list_by_teacher(teacher_id, school_id=school_id)
        return [ClassSubjectResponse.model_validate(r) for r in rows]


class FoundationalSkillEntryEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = FoundationalSkillEntryRepository(session)

    async def list_by_students_exam(
        self, school_id: int, student_ids: list[int], exam_id: int,
    ) -> list[FoundationalSkillEntryResponse]:
        rows = await self._repo.list_by_students_exam(school_id, student_ids, exam_id)
        return [FoundationalSkillEntryResponse.model_validate(r) for r in rows]

    async def list_by_student_year(
        self,
        school_id: int,
        student_id: int,
        academic_year_id: int,
    ) -> list[FoundationalSkillEntryResponse]:
        rows = await self._repo.list_by_student_year(school_id, student_id, academic_year_id)
        return [FoundationalSkillEntryResponse.model_validate(r) for r in rows]

    async def bulk_create(
        self, school_id: int, rows: list[dict[str, Any]],
    ) -> list[FoundationalSkillEntryResponse]:
        for r in rows:
            r["school_id"] = school_id
        created = await self._repo.bulk_create(rows, resource_type="FoundationalSkillEntry")
        return [FoundationalSkillEntryResponse.model_validate(x) for x in created]

    async def bulk_update(
        self, school_id: int, updates: list[dict[str, Any]],
    ) -> list[FoundationalSkillEntryResponse]:
        updated = await self._repo.bulk_update(updates, school_id=school_id)
        return [FoundationalSkillEntryResponse.model_validate(x) for x in updated]


class SubjectEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = SubjectRepository(session)

    async def get_subject(self, school_id: int, subject_id: int) -> SubjectResponse:
        obj = await self._repo.get_subject(subject_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(resource_type="Subject", resource_id=str(subject_id))
        return SubjectResponse.model_validate(obj)

    async def list_by_ids(self, school_id: int, subject_ids: list[int]) -> list[SubjectResponse]:
        if not subject_ids:
            return []
        rows = await self._repo.list_by_ids(school_id, subject_ids)
        return [SubjectResponse.model_validate(r) for r in rows]


class GradingScaleEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = GradingScaleRepository(session)

    async def get_scale(self, school_id: int, scale_id: int) -> GradingScaleResponse:
        obj = await self._repo.get_scale(scale_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(resource_type="GradingScale", resource_id=str(scale_id))
        return GradingScaleResponse.model_validate(obj)


class MarkEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = MarkRepository(session)

    async def list_by_student_exam(
        self, school_id: int, student_id: int, exam_id: int,
    ) -> list[MarkResponse]:
        rows = await self._repo.list_by_student_exam(student_id, exam_id, school_id)
        return [MarkResponse.model_validate(r) for r in rows]


class GradeDefinitionEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = GradeDefinitionRepository(session)

    async def list_definitions(self, school_id: int) -> list[GradeDefinitionResponse]:
        rows = await self._repo.list_definitions(school_id, limit=500)
        return [GradeDefinitionResponse.model_validate(r) for r in rows]


class CoScholasticGradeEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = CoScholasticGradeRepository(session)

    async def list_by_student(self, school_id: int, student_id: int, *, exam_id: int) -> list[CoScholasticGradeResponse]:
        rows = await self._repo.list_by_student(school_id, student_id, exam_id=exam_id)
        return [CoScholasticGradeResponse.model_validate(r) for r in rows]


class ReportCardTemplateEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = ReportCardTemplateRepository(session)

    async def get_default_template(self, school_id: int, *, academic_year_id: int) -> ReportCardTemplateResponse | None:
        obj = await self._repo.get_default_template(school_id, academic_year_id=academic_year_id)
        if obj is None:
            return None
        return ReportCardTemplateResponse.model_validate(obj)


class StudentReportCardEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = StudentReportCardRepository(session)

    async def get_by_student_exam(self, school_id: int, student_id: int, exam_id: int) -> StudentReportCardResponse | None:
        obj = await self._repo.get_by_student_exam(student_id, exam_id, school_id)
        if obj is None:
            return None
        return StudentReportCardResponse.model_validate(obj)


class ClassEntityService:
    def __init__(self, session: AsyncSession) -> None:
        self._repo = ClassRepository(session)

    async def get_class(self, class_id: int, school_id: int) -> ClassResponse:
        obj = await self._repo.get_class(class_id, school_id)
        if obj is None:
            raise ResourceNotFoundError(resource_type="Class", resource_id=str(class_id))
        return ClassResponse.model_validate(obj)

