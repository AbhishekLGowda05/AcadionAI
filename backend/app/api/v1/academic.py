"""
Academic Module API Endpoints (v1)

Comprehensive REST API for all academic structure management including:
- Streams, Subjects, Classes, Class Periods
- Curriculum Structure, Teaching Plans, Syllabus Coverage
- Exams, Marks, Grading
- Question Bank, Objective Exams
- Baseline Assessments, Co-Scholastic Areas
- Report Cards
"""

from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, Query, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user, get_db, require_module, require_role
from app.modules.academic.schemas import (
    # Phase 1
    StreamCreate,
    StreamUpdate,
    StreamResponse,
    SubjectCreate,
    SubjectUpdate,
    SubjectResponse,
    StreamSubjectCreate,
    StreamSubjectResponse,
    ClassCreate,
    ClassUpdate,
    ClassResponse,
    ClassSubjectCreate,
    ClassSubjectUpdate,
    ClassSubjectResponse,
    ClassPeriodCreate,
    ClassPeriodUpdate,
    ClassPeriodResponse,
    # Phase 2
    CurriculumStructureCreate,
    CurriculumStructureUpdate,
    CurriculumStructureResponse,
    TeachingPlanTemplateCreate,
    TeachingPlanTemplateUpdate,
    TeachingPlanTemplateResponse,
    TeachingPlanCreate,
    TeachingPlanUpdate,
    TeachingPlanResponse,
    SyllabusCoverageCreate,
    SyllabusCoverageUpdate,
    SyllabusCoverageResponse,
    # Phase 3
    ExamTypeCreate,
    ExamTypeUpdate,
    ExamTypeResponse,
    ExamCreate,
    ExamUpdate,
    ExamResponse,
    ExamClassMappingCreate,
    ExamClassMappingResponse,
    MarkCreate,
    MarkUpdate,
    MarkResponse,
    MarkBulkEntryList,
    SubjectStatisticsResponse,
    # New schemas
    ClassStudentResponse,
    ClassSummaryResponse,
    ClassBulkCreate,
    AssignClassTeacherRequest,
    SubjectBulkCreate,
    SubjectClassResponse,
    ExamKPIResponse,
    MarksStatusResponse,
    RanklistEntryResponse,
    MarksKPIResponse,
    ClassPerformanceBarResponse,
    ClassPerformanceBarItem,
    StudentProgressionResponse,
    StudentProgressionItem,
    SubjectTrendResponse,
    SubjectTrendItem,
    StudentExamMarksResponse,
    GradingScaleCreate,
    GradingScaleUpdate,
    GradingScaleResponse,
    GradeDefinitionCreate,
    GradeDefinitionUpdate,
    GradeDefinitionResponse,
    # Phase 4
    QuestionBankCreate,
    QuestionBankUpdate,
    QuestionBankResponse,
    QuestionBankBulkCreate,
    ObjectiveExamCreate,
    ObjectiveExamUpdate,
    ObjectiveExamResponse,
    ObjectiveExamQuestionCreate,
    ObjectiveExamQuestionResponse,
    StudentObjectiveAnswerCreate,
    StudentObjectiveAnswerResponse,
    StudentObjectiveAnswerBulkCreate,
    CorrectnessSummaryResponse,
    ObjectiveExamResultCreate,
    ObjectiveExamResultResponse,
    # Phase 5
    BaselineAssessmentCreate,
    BaselineAssessmentUpdate,
    BaselineAssessmentResponse,
    BaselineAssessmentScoreCreate,
    BaselineAssessmentScoreUpdate,
    BaselineAssessmentScoreResponse,
    BaselineScoreBulkCreate,
    ProficiencyDistributionResponse,
    CoScholasticAreaCreate,
    CoScholasticAreaUpdate,
    CoScholasticAreaResponse,
    CoScholasticGradeCreate,
    CoScholasticGradeUpdate,
    CoScholasticGradeResponse,
    CoScholasticGradeBulkCreate,
    ReportCardTemplateCreate,
    ReportCardTemplateUpdate,
    ReportCardTemplateResponse,
    StudentReportCardCreate,
    StudentReportCardUpdate,
    StudentReportCardResponse,
    PublishBatchRequest,
)
from app.modules.academic.services import (
    StreamService,
    SubjectService,
    StreamSubjectService,
    ClassService,
    ClassSubjectService,
    ClassPeriodService,
    CurriculumStructureService,
    TeachingPlanTemplateService,
    TeachingPlanService,
    SyllabusCoverageService,
    ExamTypeService,
    ExamService,
    ExamClassMappingService,
    MarkService,
    GradingScaleService,
    GradeDefinitionService,
    QuestionBankService,
    ObjectiveExamService,
    StudentObjectiveAnswerService,
    ObjectiveExamResultService,
    BaselineAssessmentService,
    BaselineAssessmentScoreService,
    CoScholasticAreaService,
    CoScholasticGradeService,
    ReportCardTemplateService,
    StudentReportCardService,
)


class JwtUserClaims(BaseModel):
    """Validated JWT-derived identity (not exposed in API responses)."""

    model_config = ConfigDict(extra="ignore")

    user_id: str
    email: str = ""
    school_id: int  # MUST be int — academic module always requires a school
    role: str
    is_active: bool = True
    exp: int | None = None

    @field_validator("school_id", mode="before")
    @classmethod
    def coerce_school_id(cls, v: Any) -> int:
        if v is None:
            raise ValueError("school_id is required for academic module access")
        return int(v)


async def get_jwt_user_claims(
    user: dict[str, Any] = Depends(get_current_user),
) -> JwtUserClaims:
    return JwtUserClaims.model_validate(user)


# ── Role-scoped dependency helpers ─────────────────────────────────────
# Mirrors ``app.modules.hr.api.get_hr_admin_user`` pattern.
# Each returns JwtUserClaims so ALL downstream code stays unchanged.

_ADMIN_ROLES = ["admin", "school_admin", "super_admin", "principal"]
_STAFF_ROLES = [*_ADMIN_ROLES, "staff"]
_TEACHER_ROLES = [*_STAFF_ROLES, "teacher", "faculty", "class_teacher"]


async def get_academic_admin(
    user: dict[str, Any] = Depends(require_role(_ADMIN_ROLES)),
) -> JwtUserClaims:
    """Admin/Principal only — structure & config mutations."""
    return JwtUserClaims.model_validate(user)


async def get_academic_teacher(
    user: dict[str, Any] = Depends(require_role(_TEACHER_ROLES)),
) -> JwtUserClaims:
    """Teacher + Admin — marks entry, skill entry, grades."""
    return JwtUserClaims.model_validate(user)


async def get_academic_staff(
    user: dict[str, Any] = Depends(require_role(_STAFF_ROLES)),
) -> JwtUserClaims:
    """Any staff member — for staff-restricted read operations."""
    return JwtUserClaims.model_validate(user)


# ── Standardized response schemas for bulk / batch operations ──────────


class BulkUpsertResponse(BaseModel):
    """Response for bulk upsert operations."""
    upserted: int = Field(..., ge=0)


class PublishBatchResponse(BaseModel):
    """Response for batch publish operations."""
    published: int = Field(..., ge=0)


class RankComputeResponse(BaseModel):
    """Response for rank computation operations."""
    ranked: int = Field(..., ge=0)


class CoverageSummaryResponse(BaseModel):
    """Response for syllabus coverage summary."""
    not_started: int = Field(..., ge=0)
    in_progress: int = Field(..., ge=0)
    completed: int = Field(..., ge=0)
    skipped: int = Field(..., ge=0)
    total: int = Field(..., ge=0)
    completion_rate: float = Field(..., ge=0.0, le=100.0)


router = APIRouter(
    prefix="/academic",
    tags=["Academic"],
    dependencies=[Depends(require_module("academic"))],
)


# ===========================================================================
# Helper to extract school_id from current user
# ===========================================================================
def get_school_id(user: JwtUserClaims) -> int:
    """Extract school_id from JWT payload — guaranteed int by JwtUserClaims validator."""
    return user.school_id


# ===========================================================================
# 1. STREAMS
# ===========================================================================


@router.post(
    "/streams",
    response_model=StreamResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new stream",
)
async def create_stream(
    data: StreamCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> StreamResponse:
    svc = StreamService(db)
    stream = await svc.create_stream(get_school_id(user), data.model_dump())
    return StreamResponse.model_validate(stream)


@router.get(
    "/streams",
    response_model=list[StreamResponse],
    summary="List all streams",
)
async def list_streams(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    is_active: bool | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[StreamResponse]:
    svc = StreamService(db)
    streams = await svc.list_streams(
        get_school_id(user), limit=limit, offset=offset, is_active=is_active,
    )
    return [StreamResponse.model_validate(s) for s in streams]


@router.get(
    "/streams/{stream_id}",
    response_model=StreamResponse,
    summary="Get a stream by ID",
)
async def get_stream(
    stream_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> StreamResponse:
    svc = StreamService(db)
    stream = await svc.get_stream(stream_id, get_school_id(user))
    return StreamResponse.model_validate(stream)


@router.patch(
    "/streams/{stream_id}",
    response_model=StreamResponse,
    summary="Update a stream",
)
async def update_stream(
    stream_id: int,
    data: StreamUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> StreamResponse:
    svc = StreamService(db)
    stream = await svc.update_stream(
        stream_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return StreamResponse.model_validate(stream)


@router.delete(
    "/streams/{stream_id}",

    status_code=status.HTTP_204_NO_CONTENT,

    summary="Delete a stream",
)
async def delete_stream(
    stream_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = StreamService(db)
    await svc.delete_stream(stream_id, get_school_id(user))


# ===========================================================================
# 2. SUBJECTS
# ===========================================================================


@router.post(
    "/subjects",
    response_model=SubjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new subject",
)
async def create_subject(
    data: SubjectCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> SubjectResponse:
    svc = SubjectService(db)
    subject = await svc.create_subject(get_school_id(user), data.model_dump())
    return SubjectResponse.model_validate(subject)


@router.get(
    "/subjects",
    response_model=list[SubjectResponse],
    summary="List all subjects",
)
async def list_subjects(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    is_active: bool | None = Query(None),
    is_compulsory: bool | None = Query(None),
    category: str | None = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[SubjectResponse]:
    svc = SubjectService(db)
    subjects = await svc.list_subjects(
        get_school_id(user),
        limit=limit,
        offset=offset,
        is_active=is_active,
        is_compulsory=is_compulsory,
        category=category,
    )
    return [SubjectResponse.model_validate(s) for s in subjects]


@router.post(
    "/subjects/bulk",
    response_model=list[SubjectResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Bulk-create subjects",
)
async def bulk_create_subjects(
    data: SubjectBulkCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> list[SubjectResponse]:
    svc = SubjectService(db)
    subjects = await svc.bulk_create_subjects(
        get_school_id(user),
        [s.model_dump() for s in data.subjects],
    )
    return [SubjectResponse.model_validate(s) for s in subjects]


@router.get(
    "/subjects/{subject_id}/classes",
    response_model=list[SubjectClassResponse],
    summary="List classes that have this subject assigned",
)
async def list_classes_for_subject(
    subject_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> list[SubjectClassResponse]:
    svc = SubjectService(db)
    rows = await svc.list_classes_for_subject(subject_id, get_school_id(user))
    return [SubjectClassResponse.model_validate(r) for r in rows]


@router.get(
    "/subjects/{subject_id}",
    response_model=SubjectResponse,
    summary="Get a subject by ID",
)
async def get_subject(
    subject_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> SubjectResponse:
    svc = SubjectService(db)
    subject = await svc.get_subject(subject_id, get_school_id(user))
    return SubjectResponse.model_validate(subject)


@router.patch(
    "/subjects/{subject_id}",
    response_model=SubjectResponse,
    summary="Update a subject",
)
async def update_subject(
    subject_id: int,
    data: SubjectUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> SubjectResponse:
    svc = SubjectService(db)
    subject = await svc.update_subject(
        subject_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return SubjectResponse.model_validate(subject)


@router.delete(
    "/subjects/{subject_id}",

    status_code=status.HTTP_204_NO_CONTENT,

    summary="Delete a subject",
)
async def delete_subject(
    subject_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = SubjectService(db)
    await svc.delete_subject(subject_id, get_school_id(user))


# ===========================================================================
# 3. STREAM-SUBJECT MAPPINGS
# ===========================================================================


@router.get(
    "/streams/{stream_id}/subjects",
    response_model=list[StreamSubjectResponse],
    summary="List subjects linked to a stream",
)
async def list_stream_subjects(
    stream_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> list[StreamSubjectResponse]:
    svc = StreamSubjectService(db)
    mappings = await svc.list_by_stream(stream_id, get_school_id(user))
    return [StreamSubjectResponse.model_validate(m) for m in mappings]


@router.post(
    "/stream-subjects",
    response_model=StreamSubjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Link a subject to a stream",
)
async def create_stream_subject(
    data: StreamSubjectCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> StreamSubjectResponse:
    svc = StreamSubjectService(db)
    mapping = await svc.create_mapping(get_school_id(user), data.model_dump())
    return StreamSubjectResponse.model_validate(mapping)


@router.delete(
    "/streams/{stream_id}/subjects/{subject_id}",

    status_code=status.HTTP_204_NO_CONTENT,

    summary="Unlink a subject from a stream",
)
async def delete_stream_subject(
    stream_id: int,
    subject_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = StreamSubjectService(db)
    await svc.delete_mapping(stream_id, subject_id, get_school_id(user))


# ===========================================================================
# 4. CLASSES
# ===========================================================================


@router.post(
    "/classes",
    response_model=ClassResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new class",
)
async def create_class(
    data: ClassCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ClassResponse:
    svc = ClassService(db)
    cls = await svc.create_class(get_school_id(user), data.model_dump())
    return ClassResponse.model_validate(cls)


@router.get(
    "/classes",
    response_model=list[ClassResponse],
    summary="List all classes",
)
async def list_classes(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    academic_year_id: int | None = Query(None),
    grade_level: int | None = Query(None),
    stream_id: int | None = Query(None),
    is_active: bool | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[ClassResponse]:
    svc = ClassService(db)
    classes = await svc.list_classes(
        get_school_id(user),
        limit=limit,
        offset=offset,
        academic_year_id=academic_year_id,
        grade_level=grade_level,
        stream_id=stream_id,
        is_active=is_active,
    )
    return [ClassResponse.model_validate(c) for c in classes]


@router.post(
    "/classes/bulk",
    response_model=list[ClassResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Bulk-create classes",
)
async def bulk_create_classes(
    data: ClassBulkCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> list[ClassResponse]:
    svc = ClassService(db)
    classes = await svc.bulk_create_classes(
        get_school_id(user),
        [c.model_dump() for c in data.classes],
    )
    return [ClassResponse.model_validate(c) for c in classes]


@router.get(
    "/classes/{class_id}",
    response_model=ClassResponse,
    summary="Get a class by ID",
)
async def get_class(
    class_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> ClassResponse:
    svc = ClassService(db)
    cls = await svc.get_class(class_id, get_school_id(user))
    return ClassResponse.model_validate(cls)


@router.patch(
    "/classes/{class_id}",
    response_model=ClassResponse,
    summary="Update a class",
)
async def update_class(
    class_id: int,
    data: ClassUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ClassResponse:
    svc = ClassService(db)
    cls = await svc.update_class(
        class_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return ClassResponse.model_validate(cls)


@router.delete(
    "/classes/{class_id}",

    status_code=status.HTTP_204_NO_CONTENT,

    summary="Delete a class",
)
async def delete_class(
    class_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = ClassService(db)
    await svc.delete_class(class_id, get_school_id(user))


@router.get(
    "/classes/{class_id}/students",
    response_model=list[ClassStudentResponse],
    summary="List students enrolled in a class",
)
async def list_students_in_class(
    class_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[ClassStudentResponse]:
    svc = ClassService(db)
    rows = await svc.list_students_in_class(
        class_id, get_school_id(user), limit=limit, offset=offset,
    )
    return [ClassStudentResponse.model_validate(r) for r in rows]


@router.get(
    "/classes/{class_id}/summary",
    response_model=ClassSummaryResponse,
    summary="Get aggregated summary for a class",
)
async def get_class_summary(
    class_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> ClassSummaryResponse:
    svc = ClassService(db)
    data = await svc.get_class_summary(class_id, get_school_id(user))
    return ClassSummaryResponse.model_validate(data)


@router.put(
    "/classes/{class_id}/teacher",
    response_model=ClassResponse,
    summary="Assign or change the class teacher",
)
async def assign_class_teacher(
    class_id: int,
    body: AssignClassTeacherRequest,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ClassResponse:
    svc = ClassService(db)
    cls = await svc.assign_class_teacher(
        class_id, get_school_id(user), body.teacher_id,
    )
    return ClassResponse.model_validate(cls)


# ===========================================================================
# 5. CLASS-SUBJECT MAPPINGS
# ===========================================================================


@router.get(
    "/classes/{class_id}/subjects",
    response_model=list[ClassSubjectResponse],
    summary="List subjects assigned to a class",
)
async def list_class_subjects(
    class_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> list[ClassSubjectResponse]:
    svc = ClassSubjectService(db)
    mappings = await svc.list_by_class(class_id, get_school_id(user))
    return [ClassSubjectResponse.model_validate(m) for m in mappings]


@router.post(
    "/class-subjects",
    response_model=ClassSubjectResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Assign a subject to a class",
)
async def create_class_subject(
    data: ClassSubjectCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ClassSubjectResponse:
    svc = ClassSubjectService(db)
    mapping = await svc.create_class_subject(get_school_id(user), data.model_dump())
    return ClassSubjectResponse.model_validate(mapping)


@router.patch(
    "/class-subjects/{class_subject_id}",
    response_model=ClassSubjectResponse,
    summary="Update a class-subject mapping",
)
async def update_class_subject(
    class_subject_id: int,
    data: ClassSubjectUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ClassSubjectResponse:
    svc = ClassSubjectService(db)
    mapping = await svc.update_class_subject(
        class_subject_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return ClassSubjectResponse.model_validate(mapping)


@router.delete(
    "/class-subjects/{class_subject_id}",

    status_code=status.HTTP_204_NO_CONTENT,

    summary="Remove a subject from a class",
)
async def delete_class_subject(
    class_subject_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = ClassSubjectService(db)
    await svc.delete_class_subject(class_subject_id, get_school_id(user))


# ===========================================================================
# 6. CLASS PERIODS
# ===========================================================================


@router.post(
    "/periods",
    response_model=ClassPeriodResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new period slot",
)
async def create_period(
    data: ClassPeriodCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ClassPeriodResponse:
    svc = ClassPeriodService(db)
    period = await svc.create_period(get_school_id(user), data.model_dump())
    return ClassPeriodResponse.model_validate(period)


@router.get(
    "/periods",
    response_model=list[ClassPeriodResponse],
    summary="List all period slots",
)
async def list_periods(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    academic_year_id: int | None = Query(None),
    period_type: str | None = Query(None, max_length=50),
    is_active: bool | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[ClassPeriodResponse]:
    svc = ClassPeriodService(db)
    periods = await svc.list_periods(
        get_school_id(user),
        academic_year_id=academic_year_id,
        period_type=period_type,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )
    return [ClassPeriodResponse.model_validate(p) for p in periods]


@router.get(
    "/periods/{period_id}",
    response_model=ClassPeriodResponse,
    summary="Get a period by ID",
)
async def get_period(
    period_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> ClassPeriodResponse:
    svc = ClassPeriodService(db)
    period = await svc.get_period(period_id, get_school_id(user))
    return ClassPeriodResponse.model_validate(period)


@router.patch(
    "/periods/{period_id}",
    response_model=ClassPeriodResponse,
    summary="Update a period",
)
async def update_period(
    period_id: int,
    data: ClassPeriodUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ClassPeriodResponse:
    svc = ClassPeriodService(db)
    period = await svc.update_period(
        period_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return ClassPeriodResponse.model_validate(period)


@router.delete(

    "/periods/{period_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a period",

)
async def delete_period(
    period_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = ClassPeriodService(db)
    await svc.delete_period(period_id, get_school_id(user))


# ===========================================================================
# 7. CURRICULUM STRUCTURE
# ===========================================================================


@router.post(
    "/curricula",
    response_model=CurriculumStructureResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new curriculum",
)
async def create_curriculum(
    data: CurriculumStructureCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> CurriculumStructureResponse:
    svc = CurriculumStructureService(db)
    curriculum = await svc.create_curriculum(get_school_id(user), data.model_dump())
    return CurriculumStructureResponse.model_validate(curriculum)


@router.get(
    "/curricula",
    response_model=list[CurriculumStructureResponse],
    summary="List all curricula",
)
async def list_curricula(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    academic_year_id: int | None = Query(None),
    grade_level: int | None = Query(None),
    subject_id: int | None = Query(None),
    is_active: bool | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[CurriculumStructureResponse]:
    svc = CurriculumStructureService(db)
    curricula = await svc.list_curricula(
        get_school_id(user),
        academic_year_id=academic_year_id,
        grade_level=grade_level,
        subject_id=subject_id,
        is_active=is_active,
        offset=offset,
        limit=limit,
    )
    return [CurriculumStructureResponse.model_validate(c) for c in curricula]


@router.get(
    "/curricula/{curriculum_id}",
    response_model=CurriculumStructureResponse,
    summary="Get a curriculum by ID",
)
async def get_curriculum(
    curriculum_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> CurriculumStructureResponse:
    svc = CurriculumStructureService(db)
    curriculum = await svc.get_curriculum(curriculum_id, get_school_id(user))
    return CurriculumStructureResponse.model_validate(curriculum)


@router.patch(
    "/curricula/{curriculum_id}",
    response_model=CurriculumStructureResponse,
    summary="Update a curriculum",
)
async def update_curriculum(
    curriculum_id: int,
    data: CurriculumStructureUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> CurriculumStructureResponse:
    svc = CurriculumStructureService(db)
    curriculum = await svc.update_curriculum(
        curriculum_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return CurriculumStructureResponse.model_validate(curriculum)


@router.delete(
    "/curricula/{curriculum_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a curriculum",
)
async def delete_curriculum(
    curriculum_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = CurriculumStructureService(db)
    await svc.delete_curriculum(curriculum_id, get_school_id(user))


# ===========================================================================
# 8. TEACHING PLAN TEMPLATES
# ===========================================================================


@router.post(
    "/teaching-plan-templates",
    response_model=TeachingPlanTemplateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a teaching plan template",
)
async def create_teaching_plan_template(
    data: TeachingPlanTemplateCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> TeachingPlanTemplateResponse:
    svc = TeachingPlanTemplateService(db)
    template = await svc.create_template(get_school_id(user), data.model_dump())
    return TeachingPlanTemplateResponse.model_validate(template)


@router.get(
    "/teaching-plan-templates",
    response_model=list[TeachingPlanTemplateResponse],
    summary="List teaching plan templates",
)
async def list_teaching_plan_templates(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    subject_id: int | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[TeachingPlanTemplateResponse]:
    svc = TeachingPlanTemplateService(db)
    templates = await svc.list_templates(
        get_school_id(user), subject_id=subject_id, offset=offset, limit=limit,
    )
    return [TeachingPlanTemplateResponse.model_validate(t) for t in templates]


@router.get(
    "/teaching-plan-templates/{template_id}",
    response_model=TeachingPlanTemplateResponse,
    summary="Get a teaching plan template by ID",
)
async def get_teaching_plan_template(
    template_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> TeachingPlanTemplateResponse:
    svc = TeachingPlanTemplateService(db)
    template = await svc.get_template(template_id, get_school_id(user))
    return TeachingPlanTemplateResponse.model_validate(template)


@router.patch(
    "/teaching-plan-templates/{template_id}",
    response_model=TeachingPlanTemplateResponse,
    summary="Update a teaching plan template",
)
async def update_teaching_plan_template(
    template_id: int,
    data: TeachingPlanTemplateUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> TeachingPlanTemplateResponse:
    svc = TeachingPlanTemplateService(db)
    template = await svc.update_template(
        template_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return TeachingPlanTemplateResponse.model_validate(template)


@router.delete(
    "/teaching-plan-templates/{template_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a teaching plan template",
)
async def delete_teaching_plan_template(
    template_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = TeachingPlanTemplateService(db)
    await svc.delete_template(template_id, get_school_id(user))


# ===========================================================================
# 9. TEACHING PLANS
# ===========================================================================


@router.post(
    "/teaching-plans",
    response_model=TeachingPlanResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a teaching plan",
)
async def create_teaching_plan(
    data: TeachingPlanCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> TeachingPlanResponse:
    svc = TeachingPlanService(db)
    plan = await svc.create_plan(get_school_id(user), data.model_dump())
    return TeachingPlanResponse.model_validate(plan)


@router.get(
    "/teaching-plans",
    response_model=list[TeachingPlanResponse],
    summary="List teaching plans",
)
async def list_teaching_plans(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    teacher_id: int | None = Query(None),
    academic_year_id: int | None = Query(None),
    subject_id: int | None = Query(None),
    class_id: int | None = Query(None),
    status: str | None = Query(None, max_length=50),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[TeachingPlanResponse]:
    svc = TeachingPlanService(db)
    plans = await svc.list_plans(
        get_school_id(user),
        teacher_id=teacher_id,
        academic_year_id=academic_year_id,
        subject_id=subject_id,
        class_id=class_id,
        status=status,
        offset=offset,
        limit=limit,
    )
    return [TeachingPlanResponse.model_validate(p) for p in plans]


@router.get(
    "/teaching-plans/{plan_id}",
    response_model=TeachingPlanResponse,
    summary="Get a teaching plan by ID",
)
async def get_teaching_plan(
    plan_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> TeachingPlanResponse:
    svc = TeachingPlanService(db)
    plan = await svc.get_plan(plan_id, get_school_id(user))
    return TeachingPlanResponse.model_validate(plan)


@router.patch(
    "/teaching-plans/{plan_id}",
    response_model=TeachingPlanResponse,
    summary="Update a teaching plan",
)
async def update_teaching_plan(
    plan_id: int,
    data: TeachingPlanUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> TeachingPlanResponse:
    svc = TeachingPlanService(db)
    plan = await svc.update_plan(
        plan_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return TeachingPlanResponse.model_validate(plan)


@router.delete(
    "/teaching-plans/{plan_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a teaching plan",
)
async def delete_teaching_plan(
    plan_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = TeachingPlanService(db)
    await svc.delete_plan(plan_id, get_school_id(user))


# ===========================================================================
# 10. SYLLABUS COVERAGE
# ===========================================================================


@router.post(
    "/syllabus-coverage",
    response_model=SyllabusCoverageResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a syllabus coverage entry",
)
async def create_syllabus_coverage(
    data: SyllabusCoverageCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> SyllabusCoverageResponse:
    svc = SyllabusCoverageService(db)
    coverage = await svc.create_coverage(get_school_id(user), data.model_dump())
    return SyllabusCoverageResponse.model_validate(coverage)


@router.get(
    "/curricula/{curriculum_id}/coverage",
    response_model=list[SyllabusCoverageResponse],
    summary="List syllabus coverage for a curriculum",
)
async def list_syllabus_coverage_by_curriculum(
    curriculum_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    class_id: int | None = Query(None),
    teacher_id: int | None = Query(None),
    status: str | None = Query(None, max_length=50),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[SyllabusCoverageResponse]:
    svc = SyllabusCoverageService(db)
    coverage = await svc.list_by_curriculum(
        curriculum_id,
        get_school_id(user),
        class_id=class_id,
        teacher_id=teacher_id,
        status=status,
        offset=offset,
        limit=limit,
    )
    return [SyllabusCoverageResponse.model_validate(c) for c in coverage]


@router.get(
    "/classes/{class_id}/syllabus-coverage",
    response_model=list[SyllabusCoverageResponse],
    summary="List syllabus coverage for a class",
)
async def list_syllabus_coverage_by_class(
    class_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    status: str | None = Query(None, max_length=50),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[SyllabusCoverageResponse]:
    svc = SyllabusCoverageService(db)
    coverage = await svc.list_by_class(
        class_id,
        get_school_id(user),
        status=status,
        offset=offset,
        limit=limit,
    )
    return [SyllabusCoverageResponse.model_validate(c) for c in coverage]


@router.get(
    "/syllabus-coverage/{coverage_id}",
    response_model=SyllabusCoverageResponse,
    summary="Get a syllabus coverage entry by ID",
)
async def get_syllabus_coverage(
    coverage_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> SyllabusCoverageResponse:
    svc = SyllabusCoverageService(db)
    coverage = await svc.get_coverage(coverage_id, get_school_id(user))
    return SyllabusCoverageResponse.model_validate(coverage)


@router.patch(
    "/syllabus-coverage/{coverage_id}",
    response_model=SyllabusCoverageResponse,
    summary="Update a syllabus coverage entry",
)
async def update_syllabus_coverage(
    coverage_id: int,
    data: SyllabusCoverageUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> SyllabusCoverageResponse:
    svc = SyllabusCoverageService(db)
    coverage = await svc.update_coverage(
        coverage_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return SyllabusCoverageResponse.model_validate(coverage)


@router.delete(
    "/syllabus-coverage/{coverage_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a syllabus coverage entry",
)
async def delete_syllabus_coverage(
    coverage_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = SyllabusCoverageService(db)
    await svc.delete_coverage(coverage_id, get_school_id(user))


@router.get(
    "/curricula/{curriculum_id}/classes/{class_id}/coverage-summary",
    response_model=CoverageSummaryResponse,
    summary="Get coverage summary for curriculum + class",
)
async def get_coverage_summary(
    curriculum_id: int,
    class_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> CoverageSummaryResponse:
    svc = SyllabusCoverageService(db)
    data = await svc.get_coverage_summary(curriculum_id, get_school_id(user), class_id)
    return CoverageSummaryResponse.model_validate(data)


# ===========================================================================
# 11. EXAM TYPES
# ===========================================================================


@router.post(
    "/exam-types",
    response_model=ExamTypeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an exam type",
)
async def create_exam_type(
    data: ExamTypeCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ExamTypeResponse:
    svc = ExamTypeService(db)
    exam_type = await svc.create_exam_type(get_school_id(user), data.model_dump())
    return ExamTypeResponse.model_validate(exam_type)


@router.get(
    "/exam-types",
    response_model=list[ExamTypeResponse],
    summary="List exam types",
)
async def list_exam_types(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[ExamTypeResponse]:
    svc = ExamTypeService(db)
    exam_types = await svc.list_exam_types(
        get_school_id(user), offset=offset, limit=limit,
    )
    return [ExamTypeResponse.model_validate(et) for et in exam_types]


@router.get(
    "/exam-types/{exam_type_id}",
    response_model=ExamTypeResponse,
    summary="Get an exam type by ID",
)
async def get_exam_type(
    exam_type_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> ExamTypeResponse:
    svc = ExamTypeService(db)
    exam_type = await svc.get_exam_type(exam_type_id, get_school_id(user))
    return ExamTypeResponse.model_validate(exam_type)


@router.patch(
    "/exam-types/{exam_type_id}",
    response_model=ExamTypeResponse,
    summary="Update an exam type",
)
async def update_exam_type(
    exam_type_id: int,
    data: ExamTypeUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ExamTypeResponse:
    svc = ExamTypeService(db)
    exam_type = await svc.update_exam_type(
        exam_type_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return ExamTypeResponse.model_validate(exam_type)


@router.delete(
    "/exam-types/{exam_type_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an exam type",
)
async def delete_exam_type(
    exam_type_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = ExamTypeService(db)
    await svc.delete_exam_type(exam_type_id, get_school_id(user))


# ===========================================================================
# 12. EXAMS
# ===========================================================================


@router.post(
    "/exams",
    response_model=ExamResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an exam",
)
async def create_exam(
    data: ExamCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
    class_ids: list[int] | None = Query(None, max_length=200),
) -> ExamResponse:
    svc = ExamService(db)
    exam = await svc.create_exam(
        get_school_id(user), data.model_dump(), class_ids=class_ids,
    )
    return ExamResponse.model_validate(exam)


@router.get(
    "/exams",
    response_model=list[ExamResponse],
    summary="List exams",
)
async def list_exams(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    academic_year_id: int | None = Query(None),
    exam_type_id: int | None = Query(None),
    is_active: bool | None = Query(None),
    is_published: bool | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[ExamResponse]:
    svc = ExamService(db)
    exams = await svc.list_exams(
        get_school_id(user),
        academic_year_id=academic_year_id,
        exam_type_id=exam_type_id,
        is_active=is_active,
        is_published=is_published,
        offset=offset,
        limit=limit,
    )
    return [ExamResponse.model_validate(e) for e in exams]


@router.get(
    "/classes/{class_id}/exams",
    response_model=list[ExamResponse],
    summary="List exams for a class",
)
async def list_exams_by_class(
    class_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    academic_year_id: int | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[ExamResponse]:
    svc = ExamService(db)
    exams = await svc.list_exams_by_class(
        get_school_id(user),
        class_id,
        academic_year_id=academic_year_id,
        offset=offset,
        limit=limit,
    )
    return [ExamResponse.model_validate(e) for e in exams]


@router.get(
    "/exams/kpi",
    response_model=ExamKPIResponse,
    summary="Get exam KPIs for a school and academic year",
)
async def get_exams_kpi(
    academic_year_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> ExamKPIResponse:
    svc = ExamService(db)
    data = await svc.get_exams_kpi(get_school_id(user), academic_year_id)
    return ExamKPIResponse.model_validate(data)


@router.get(
    "/exams/{exam_id}",
    response_model=ExamResponse,
    summary="Get an exam by ID",
)
async def get_exam(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> ExamResponse:
    svc = ExamService(db)
    exam = await svc.get_exam(exam_id, get_school_id(user))
    return ExamResponse.model_validate(exam)


@router.patch(
    "/exams/{exam_id}",
    response_model=ExamResponse,
    summary="Update an exam",
)
async def update_exam(
    exam_id: int,
    data: ExamUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ExamResponse:
    svc = ExamService(db)
    exam = await svc.update_exam(
        exam_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return ExamResponse.model_validate(exam)


@router.post(
    "/exams/{exam_id}/publish",
    response_model=ExamResponse,
    summary="Publish an exam",
)
async def publish_exam(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ExamResponse:
    svc = ExamService(db)
    exam = await svc.publish_exam(exam_id, get_school_id(user))
    return ExamResponse.model_validate(exam)


@router.delete(
    "/exams/{exam_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an exam",
)
async def delete_exam(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = ExamService(db)
    await svc.delete_exam(exam_id, get_school_id(user))


# ===========================================================================
# 13. EXAM-CLASS MAPPINGS
# ===========================================================================


@router.get(
    "/exams/{exam_id}/classes",
    response_model=list[ExamClassMappingResponse],
    summary="List classes mapped to an exam",
)
async def list_exam_classes(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> list[ExamClassMappingResponse]:
    svc = ExamClassMappingService(db)
    mappings = await svc.list_by_exam(exam_id, get_school_id(user))
    return [ExamClassMappingResponse.model_validate(m) for m in mappings]


@router.post(
    "/exam-class-mappings",
    response_model=ExamClassMappingResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Map an exam to a class",
)
async def add_exam_class_mapping(
    data: ExamClassMappingCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ExamClassMappingResponse:
    svc = ExamClassMappingService(db)
    mapping = await svc.add_mapping(get_school_id(user), data.model_dump())
    return ExamClassMappingResponse.model_validate(mapping)


@router.delete(
    "/exams/{exam_id}/classes/{class_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove an exam-class mapping",
)
async def remove_exam_class_mapping(
    exam_id: int,
    class_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = ExamClassMappingService(db)
    await svc.remove_mapping(exam_id, class_id, get_school_id(user))


# ===========================================================================
# 14. MARKS
# ===========================================================================


@router.post(
    "/marks",
    response_model=MarkResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a mark entry",
)
async def create_mark(
    data: MarkCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> MarkResponse:
    svc = MarkService(db)
    mark = await svc.create_mark(get_school_id(user), data.model_dump())
    return MarkResponse.model_validate(mark)


@router.get(
    "/marks/kpi",
    response_model=MarksKPIResponse,
    summary="Marks KPIs for an academic year",
)
async def get_marks_kpi(
    academic_year_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> MarksKPIResponse:
    svc = MarkService(db)
    data = await svc.get_marks_kpi(get_school_id(user), academic_year_id)
    return MarksKPIResponse.model_validate(data)


@router.get(
    "/marks/{mark_id}",
    response_model=MarkResponse,
    summary="Get a mark by ID",
)
async def get_mark(
    mark_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> MarkResponse:
    svc = MarkService(db)
    mark = await svc.get_mark(mark_id, get_school_id(user))
    return MarkResponse.model_validate(mark)


@router.get(
    "/students/{student_id}/exams/{exam_id}/marks",
    response_model=list[MarkResponse],
    summary="List marks for a student in an exam",
)
async def list_marks_by_student_exam(
    student_id: int,
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> list[MarkResponse]:
    svc = MarkService(db)
    marks = await svc.list_by_student_exam(student_id, exam_id, get_school_id(user))
    return [MarkResponse.model_validate(m) for m in marks]


@router.get(
    "/exams/{exam_id}/subjects/{subject_id}/marks",
    response_model=list[MarkResponse],
    summary="List marks for a subject in an exam (mark entry sheet)",
)
async def list_marks_by_exam_subject(
    exam_id: int,
    subject_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[MarkResponse]:
    svc = MarkService(db)
    marks = await svc.list_by_exam_subject(
        get_school_id(user), exam_id, subject_id, offset=offset, limit=limit,
    )
    return [MarkResponse.model_validate(m) for m in marks]


@router.patch(
    "/marks/{mark_id}",
    response_model=MarkResponse,
    summary="Update a mark entry",
)
async def update_mark(
    mark_id: int,
    data: MarkUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> MarkResponse:
    svc = MarkService(db)
    mark = await svc.update_mark(
        mark_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return MarkResponse.model_validate(mark)


@router.delete(
    "/marks/{mark_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a mark entry",
)
async def delete_mark(
    mark_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = MarkService(db)
    await svc.delete_mark(mark_id, get_school_id(user))


@router.post(
    "/marks/bulk",
    response_model=BulkUpsertResponse,
    summary="Bulk insert/update marks",
)
async def bulk_upsert_marks(
    data: Annotated[MarkBulkEntryList, Body(max_length=500)],
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> BulkUpsertResponse:
    svc = MarkService(db)
    count = await svc.bulk_upsert_marks(
        get_school_id(user), [m.model_dump() for m in data.root],
    )
    return BulkUpsertResponse(upserted=count)


@router.get(
    "/exams/{exam_id}/subjects/{subject_id}/statistics",
    response_model=SubjectStatisticsResponse,
    summary="Get statistics for a subject in an exam",
)
async def get_subject_statistics(
    exam_id: int,
    subject_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> SubjectStatisticsResponse:
    svc = MarkService(db)
    stats = await svc.get_subject_statistics(get_school_id(user), exam_id, subject_id)
    return SubjectStatisticsResponse.model_validate(stats)


@router.post(
    "/marks/{mark_id}/auto-grade",
    response_model=MarkResponse,
    summary="Auto-assign grade based on marks",
)
async def auto_assign_grade(
    mark_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
    academic_year_id: int | None = Query(None),
) -> MarkResponse:
    svc = MarkService(db)
    mark = await svc.auto_assign_grade(
        mark_id, get_school_id(user), academic_year_id=academic_year_id,
    )
    return MarkResponse.model_validate(mark)


@router.get(
    "/exams/{exam_id}/classes/{class_id}/marks-status",
    response_model=MarksStatusResponse,
    summary="Marks entry status for an exam + class",
)
async def get_marks_entry_status(
    exam_id: int,
    class_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> MarksStatusResponse:
    svc = MarkService(db)
    data = await svc.get_marks_entry_status(exam_id, class_id, get_school_id(user))
    return MarksStatusResponse.model_validate(data)


@router.get(
    "/exams/{exam_id}/classes/{class_id}/ranklist",
    response_model=list[RanklistEntryResponse],
    summary="Class ranklist for a given exam",
)
async def get_class_ranklist(
    exam_id: int,
    class_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> list[RanklistEntryResponse]:
    svc = MarkService(db)
    rows = await svc.compute_class_ranklist(exam_id, class_id, get_school_id(user))
    return [RanklistEntryResponse.model_validate(r) for r in rows]


@router.get(
    "/marks/classes/{class_id}/performance",
    response_model=ClassPerformanceBarResponse,
    summary="Bar-chart: avg marks per exam for a class",
)
async def get_class_exam_performance(
    class_id: int,
    academic_year_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> ClassPerformanceBarResponse:
    svc = MarkService(db)
    items = await svc.get_class_exam_performance(
        get_school_id(user), academic_year_id, class_id,
    )
    return ClassPerformanceBarResponse(
        items=[ClassPerformanceBarItem.model_validate(i) for i in items],
    )


@router.get(
    "/marks/students/{student_id}/subjects/{subject_id}/progression",
    response_model=StudentProgressionResponse,
    summary="Line-chart: student marks per exam for a subject",
)
async def get_student_subject_progression(
    student_id: int,
    subject_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> StudentProgressionResponse:
    svc = MarkService(db)
    items = await svc.get_student_subject_progression(
        get_school_id(user), student_id, subject_id,
    )
    return StudentProgressionResponse(
        items=[StudentProgressionItem.model_validate(i) for i in items],
    )


@router.get(
    "/marks/classes/{class_id}/subjects/{subject_id}/trend",
    response_model=SubjectTrendResponse,
    summary="Trend: class avg for a subject across exams",
)
async def get_class_subject_trend(
    class_id: int,
    subject_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> SubjectTrendResponse:
    svc = MarkService(db)
    items = await svc.get_class_subject_trend(
        get_school_id(user), class_id, subject_id,
    )
    return SubjectTrendResponse(
        items=[SubjectTrendItem.model_validate(i) for i in items],
    )


@router.get(
    "/marks/students/{student_id}/exams/{exam_id}",
    response_model=list[StudentExamMarksResponse],
    summary="All subject marks for a student in a given exam",
)
async def get_student_exam_marks(
    student_id: int,
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> list[StudentExamMarksResponse]:
    svc = MarkService(db)
    rows = await svc.get_student_exam_marks(
        get_school_id(user), student_id, exam_id,
    )
    return [StudentExamMarksResponse.model_validate(r) for r in rows]


# ===========================================================================
# 15. GRADING SCALES
# ===========================================================================


@router.post(
    "/grading-scales",
    response_model=GradingScaleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a grading scale",
)
async def create_grading_scale(
    data: GradingScaleCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> GradingScaleResponse:
    svc = GradingScaleService(db)
    scale = await svc.create_scale(get_school_id(user), data.model_dump())
    return GradingScaleResponse.model_validate(scale)


@router.get(
    "/grading-scales",
    response_model=list[GradingScaleResponse],
    summary="List grading scales",
)
async def list_grading_scales(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    academic_year_id: int | None = Query(None),
    is_active: bool | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[GradingScaleResponse]:
    svc = GradingScaleService(db)
    scales = await svc.list_scales(
        get_school_id(user),
        academic_year_id=academic_year_id,
        is_active=is_active,
        offset=offset,
        limit=limit,
    )
    return [GradingScaleResponse.model_validate(s) for s in scales]


@router.get(
    "/grading-scales/{scale_id}",
    response_model=GradingScaleResponse,
    summary="Get a grading scale by ID",
)
async def get_grading_scale(
    scale_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> GradingScaleResponse:
    svc = GradingScaleService(db)
    scale = await svc.get_scale(scale_id, get_school_id(user))
    return GradingScaleResponse.model_validate(scale)


@router.patch(
    "/grading-scales/{scale_id}",
    response_model=GradingScaleResponse,
    summary="Update a grading scale",
)
async def update_grading_scale(
    scale_id: int,
    data: GradingScaleUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> GradingScaleResponse:
    svc = GradingScaleService(db)
    scale = await svc.update_scale(
        scale_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return GradingScaleResponse.model_validate(scale)


@router.delete(
    "/grading-scales/{scale_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a grading scale",
)
async def delete_grading_scale(
    scale_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = GradingScaleService(db)
    await svc.delete_scale(scale_id, get_school_id(user))


# ===========================================================================
# 16. GRADE DEFINITIONS
# ===========================================================================


@router.post(
    "/grade-definitions",
    response_model=GradeDefinitionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a grade definition",
)
async def create_grade_definition(
    data: GradeDefinitionCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> GradeDefinitionResponse:
    svc = GradeDefinitionService(db)
    definition = await svc.create_definition(get_school_id(user), data.model_dump())
    return GradeDefinitionResponse.model_validate(definition)


@router.get(
    "/grade-definitions",
    response_model=list[GradeDefinitionResponse],
    summary="List grade definitions",
)
async def list_grade_definitions(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    academic_year_id: int | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[GradeDefinitionResponse]:
    svc = GradeDefinitionService(db)
    definitions = await svc.list_definitions(
        get_school_id(user),
        academic_year_id=academic_year_id,
        offset=offset,
        limit=limit,
    )
    return [GradeDefinitionResponse.model_validate(d) for d in definitions]


@router.get(
    "/grade-definitions/{definition_id}",
    response_model=GradeDefinitionResponse,
    summary="Get a grade definition by ID",
)
async def get_grade_definition(
    definition_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> GradeDefinitionResponse:
    svc = GradeDefinitionService(db)
    definition = await svc.get_definition(definition_id, get_school_id(user))
    return GradeDefinitionResponse.model_validate(definition)


@router.patch(
    "/grade-definitions/{definition_id}",
    response_model=GradeDefinitionResponse,
    summary="Update a grade definition",
)
async def update_grade_definition(
    definition_id: int,
    data: GradeDefinitionUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> GradeDefinitionResponse:
    svc = GradeDefinitionService(db)
    definition = await svc.update_definition(
        definition_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return GradeDefinitionResponse.model_validate(definition)


@router.delete(
    "/grade-definitions/{definition_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a grade definition",
)
async def delete_grade_definition(
    definition_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = GradeDefinitionService(db)
    await svc.delete_definition(definition_id, get_school_id(user))


@router.get(
    "/grade-definitions/resolve",
    response_model=GradeDefinitionResponse,
    summary="Resolve grade for a percentage",
)
async def resolve_grade(
    percentage: float = Query(..., ge=0.0, le=100.0),
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    academic_year_id: int | None = Query(None),
) -> GradeDefinitionResponse:
    svc = GradeDefinitionService(db)
    definition = await svc.resolve_grade(
        get_school_id(user), percentage, academic_year_id=academic_year_id,
    )
    return GradeDefinitionResponse.model_validate(definition)


# ===========================================================================
# 17. QUESTION BANK
# ===========================================================================


@router.post(
    "/questions",
    response_model=QuestionBankResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a question",
)
async def create_question(
    data: QuestionBankCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> QuestionBankResponse:
    svc = QuestionBankService(db)
    question = await svc.create_question(get_school_id(user), data.model_dump())
    return QuestionBankResponse.model_validate(question)


@router.get(
    "/questions",
    response_model=list[QuestionBankResponse],
    summary="List questions",
)
async def list_questions(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    subject_id: int | None = Query(None),
    complexity_level: str | None = Query(None, max_length=50),
    question_type: str | None = Query(None, max_length=50),
    topic_tag: str | None = Query(None, max_length=100),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[QuestionBankResponse]:
    svc = QuestionBankService(db)
    questions = await svc.list_questions(
        get_school_id(user),
        subject_id=subject_id,
        complexity_level=complexity_level,
        question_type=question_type,
        topic_tag=topic_tag,
        offset=offset,
        limit=limit,
    )
    return [QuestionBankResponse.model_validate(q) for q in questions]


@router.get(
    "/questions/{question_id}",
    response_model=QuestionBankResponse,
    summary="Get a question by ID",
)
async def get_question(
    question_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> QuestionBankResponse:
    svc = QuestionBankService(db)
    question = await svc.get_question(question_id, get_school_id(user))
    return QuestionBankResponse.model_validate(question)


@router.patch(
    "/questions/{question_id}",
    response_model=QuestionBankResponse,
    summary="Update a question",
)
async def update_question(
    question_id: int,
    data: QuestionBankUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> QuestionBankResponse:
    svc = QuestionBankService(db)
    question = await svc.update_question(
        question_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return QuestionBankResponse.model_validate(question)


@router.delete(
    "/questions/{question_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a question",
)
async def delete_question(
    question_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = QuestionBankService(db)
    await svc.delete_question(question_id, get_school_id(user))


@router.post(
    "/questions/bulk",
    response_model=list[QuestionBankResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Bulk create questions",
)
async def bulk_create_questions(
    data: QuestionBankBulkCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> list[QuestionBankResponse]:
    svc = QuestionBankService(db)
    questions = await svc.bulk_create_questions(
        get_school_id(user), [q.model_dump() for q in data.questions],
    )
    return [QuestionBankResponse.model_validate(q) for q in questions]


# ===========================================================================
# 18. OBJECTIVE EXAMS
# ===========================================================================


@router.post(
    "/objective-exams",
    response_model=ObjectiveExamResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an objective exam",
)
async def create_objective_exam(
    data: ObjectiveExamCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ObjectiveExamResponse:
    svc = ObjectiveExamService(db)
    exam = await svc.create_exam(
        get_school_id(user),
        data.model_dump(),   # contains question_ids already
    )
    return ObjectiveExamResponse.model_validate(exam)


@router.get(
    "/objective-exams",
    response_model=list[ObjectiveExamResponse],
    summary="List objective exams",
)
async def list_objective_exams(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    academic_year_id: int | None = Query(None),
    is_published: bool | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[ObjectiveExamResponse]:
    svc = ObjectiveExamService(db)
    exams = await svc.list_exams(
        get_school_id(user),
        academic_year_id=academic_year_id,
        is_published=is_published,
        offset=offset,
        limit=limit,
    )
    return [ObjectiveExamResponse.model_validate(e) for e in exams]


@router.get(
    "/objective-exams/{exam_id}",
    response_model=ObjectiveExamResponse,
    summary="Get an objective exam by ID",
)
async def get_objective_exam(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> ObjectiveExamResponse:
    svc = ObjectiveExamService(db)
    exam = await svc.get_exam(exam_id, get_school_id(user))
    return ObjectiveExamResponse.model_validate(exam)


@router.get(
    "/objective-exams/key/{exam_key}",
    response_model=ObjectiveExamResponse,
    summary="Get an objective exam by exam key",
)
async def get_objective_exam_by_key(
    exam_key: str,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> ObjectiveExamResponse:
    svc = ObjectiveExamService(db)
    exam = await svc.get_by_exam_key(exam_key, get_school_id(user))
    return ObjectiveExamResponse.model_validate(exam)


@router.patch(
    "/objective-exams/{exam_id}",
    response_model=ObjectiveExamResponse,
    summary="Update an objective exam",
)
async def update_objective_exam(
    exam_id: int,
    data: ObjectiveExamUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ObjectiveExamResponse:
    svc = ObjectiveExamService(db)
    exam = await svc.update_exam(
        exam_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return ObjectiveExamResponse.model_validate(exam)


@router.post(
    "/objective-exams/{exam_id}/publish",
    response_model=ObjectiveExamResponse,
    summary="Publish an objective exam",
)
async def publish_objective_exam(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ObjectiveExamResponse:
    svc = ObjectiveExamService(db)
    exam = await svc.publish_exam(exam_id, get_school_id(user))
    return ObjectiveExamResponse.model_validate(exam)


@router.delete(
    "/objective-exams/{exam_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an objective exam",
)
async def delete_objective_exam(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = ObjectiveExamService(db)
    await svc.delete_exam(exam_id, get_school_id(user))


@router.get(
    "/objective-exams/{exam_id}/questions",
    response_model=list[ObjectiveExamQuestionResponse],
    summary="List questions in an objective exam",
)
async def list_objective_exam_questions(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[ObjectiveExamQuestionResponse]:
    svc = ObjectiveExamService(db)
    questions = await svc.list_questions(
        exam_id, get_school_id(user), offset=offset, limit=limit,
    )
    return [ObjectiveExamQuestionResponse.model_validate(q) for q in questions]


@router.post(
    "/objective-exams/{exam_id}/questions",
    response_model=ObjectiveExamQuestionResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a question to an objective exam",
)
async def add_objective_exam_question(
    exam_id: int,
    data: ObjectiveExamQuestionCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ObjectiveExamQuestionResponse:
    svc = ObjectiveExamService(db)
    link = await svc.add_question(
        exam_id,
        get_school_id(user),
        data.question_id,
        question_order=data.question_order,
        marks_assigned=data.marks_assigned,
    )
    return ObjectiveExamQuestionResponse.model_validate(link)


@router.delete(
    "/objective-exams/{exam_id}/questions/{question_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a question from an objective exam",
)
async def remove_objective_exam_question(
    exam_id: int,
    question_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = ObjectiveExamService(db)
    await svc.remove_question(exam_id, get_school_id(user), question_id)


# ===========================================================================
# 19. STUDENT OBJECTIVE ANSWERS
# ===========================================================================


@router.post(
    "/objective-answers",
    response_model=StudentObjectiveAnswerResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Submit an answer for an objective exam question",
)
async def submit_objective_answer(
    data: StudentObjectiveAnswerCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> StudentObjectiveAnswerResponse:
    svc = StudentObjectiveAnswerService(db)
    answer = await svc.submit_answer(get_school_id(user), data.model_dump())
    return StudentObjectiveAnswerResponse.model_validate(answer)

@router.post(
    "/students/{student_id}/objective-exams/{exam_id}/answer",
    response_model=StudentObjectiveAnswerResponse,
    summary="Submit a single answer",
)
async def submit_student_answer(
    student_id: int,
    exam_id: int,
    payload: StudentObjectiveAnswerCreate,  # ✅ Only accepts question_id and selected_option_id
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> StudentObjectiveAnswerResponse:
    """
    Submit a single answer. 
    ✅ is_correct and marks_obtained are automatically calculated server-side.
    """
    svc = StudentObjectiveAnswerService(db)
    data = {
        **payload.model_dump(),
        "student_id": student_id,
        "exam_id": exam_id,
    }
    result = await svc.submit_answer(get_school_id(user), data)
    return StudentObjectiveAnswerResponse.model_validate(result)

@router.get(
    "/students/{student_id}/objective-exams/{exam_id}/answers",
    response_model=list[StudentObjectiveAnswerResponse],
    summary="List student answers for an objective exam",
)
async def list_student_objective_answers(
    student_id: int,
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> list[StudentObjectiveAnswerResponse]:
    svc = StudentObjectiveAnswerService(db)
    answers = await svc.list_by_student_exam(get_school_id(user), student_id, exam_id)
    return [StudentObjectiveAnswerResponse.model_validate(a) for a in answers]


@router.post(
    "/students/{student_id}/objective-exams/{exam_id}/answers/bulk",
    response_model=list[StudentObjectiveAnswerResponse],
    summary="Bulk submit answers",
    description="Submit multiple answers at once. Each answer's is_correct and marks_obtained are automatically calculated.",
    status_code=201,  # Created
)
async def bulk_submit_student_answers(
    student_id: int,
    exam_id: int,
    payload: StudentObjectiveAnswerBulkCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> list[StudentObjectiveAnswerResponse]:
    """
    Bulk submit multiple answers for a student in an exam.
    
    ✅ Each answer's is_correct and marks_obtained are auto-calculated server-side.
    ✅ Validates that all questions are linked to the exam.
    ✅ Validates that the exam is published.
    ✅ Returns detailed response with timestamp for each answer.
    
    Args:
        student_id: Student ID
        exam_id: Exam ID
        payload: List of answers with question_id and selected_option_id
        
    Returns:
        List of StudentObjectiveAnswerResponse with calculated fields
        
    Raises:
        404: If exam or question link not found
        400: If exam is not published
    """
    svc = StudentObjectiveAnswerService(db)
    
    results = await svc.bulk_submit_answers(
        get_school_id(user),
        exam_id,
        student_id,
        [a.model_dump() for a in payload.answers]
    )
    return [StudentObjectiveAnswerResponse.model_validate(r) for r in results]


@router.get(
    "/students/{student_id}/objective-exams/{exam_id}/summary",
    response_model=CorrectnessSummaryResponse,
    summary="Get answer summary for a student",
    description="Get total, attempted, correct, and wrong answer counts for a student's exam attempt."
)
async def get_student_answer_summary(
    student_id: int,
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> CorrectnessSummaryResponse:
    """
    Get the correctness summary for a student's exam attempt.
    
    Returns:
    - total: Total questions in the exam
    - attempted: Questions the student attempted (non-null answers)
    - correct: Questions answered correctly
    - wrong: Questions answered incorrectly but attempted
    """
    svc = StudentObjectiveAnswerService(db)
    summary = await svc.get_student_summary(
        get_school_id(user), 
        student_id, 
        exam_id
    )
    return CorrectnessSummaryResponse.model_validate(summary)


# ===========================================================================
# 20. OBJECTIVE EXAM RESULTS
# ===========================================================================


@router.post(
    "/objective-exam-results",
    response_model=ObjectiveExamResultResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an objective exam result",
)
async def create_objective_exam_result(
    data: ObjectiveExamResultCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ObjectiveExamResultResponse:
    svc = ObjectiveExamResultService(db)
    result = await svc.create_result(get_school_id(user), data.model_dump())
    return ObjectiveExamResultResponse.model_validate(result)


@router.get(
    "/objective-exam-results/{result_id}",
    response_model=ObjectiveExamResultResponse,
    summary="Get an objective exam result by ID",
)
async def get_objective_exam_result(
    result_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> ObjectiveExamResultResponse:
    svc = ObjectiveExamResultService(db)
    result = await svc.get_result(result_id, get_school_id(user))
    return ObjectiveExamResultResponse.model_validate(result)


@router.get(
    "/objective-exams/{exam_id}/students/{student_id}/result",
    response_model=ObjectiveExamResultResponse,
    summary="Get a student's result for an objective exam",
)
async def get_student_objective_exam_result(
    exam_id: int,
    student_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> ObjectiveExamResultResponse:
    svc = ObjectiveExamResultService(db)
    result = await svc.get_student_result(get_school_id(user), exam_id, student_id)
    return ObjectiveExamResultResponse.model_validate(result)


@router.get(
    "/objective-exams/{exam_id}/results",
    response_model=list[ObjectiveExamResultResponse],
    summary="List all results for an objective exam",
)
async def list_objective_exam_results(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[ObjectiveExamResultResponse]:
    svc = ObjectiveExamResultService(db)
    results = await svc.list_by_exam(
        get_school_id(user), exam_id, offset=offset, limit=limit,
    )
    return [ObjectiveExamResultResponse.model_validate(r) for r in results]


@router.get(
    "/students/{student_id}/objective-exam-results",
    response_model=list[ObjectiveExamResultResponse],
    summary="List all objective exam results for a student",
)
async def list_student_objective_exam_results(
    student_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[ObjectiveExamResultResponse]:
    svc = ObjectiveExamResultService(db)
    results = await svc.list_by_student(
        get_school_id(user), student_id, offset=offset, limit=limit,
    )
    return [ObjectiveExamResultResponse.model_validate(r) for r in results]


@router.post(
    "/objective-exams/{exam_id}/students/{student_id}/evaluate",
    response_model=ObjectiveExamResultResponse,
    summary="Evaluate student and create/update result",
    description="Evaluate a student's exam by aggregating their answers and computing marks and percentage."
)
async def evaluate_student_objective_exam(
    exam_id: int,
    student_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> ObjectiveExamResultResponse:
    """
    Evaluate a student's exam by:
    1. Aggregating all their submitted answers
    2. Computing total marks obtained
    3. Computing percentage
    4. Creating or updating the result record
    """
    svc = ObjectiveExamResultService(db)
    result = await svc.evaluate_student(
        get_school_id(user),
        exam_id,
        student_id
    )
    return ObjectiveExamResultResponse.model_validate(result)


@router.post(
    "/objective-exams/{exam_id}/compute-ranks",
    response_model=RankComputeResponse,
    summary="Compute and assign ranks for an objective exam",
)
async def compute_objective_exam_ranks(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> RankComputeResponse:
    svc = ObjectiveExamResultService(db)
    count = await svc.compute_ranks(get_school_id(user), exam_id)
    return RankComputeResponse(ranked=count)


@router.delete(
    "/objective-exam-results/{result_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an objective exam result",
)
async def delete_objective_exam_result(
    result_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = ObjectiveExamResultService(db)
    await svc.delete_result(result_id, get_school_id(user))


# ===========================================================================
# 21. BASELINE ASSESSMENTS
# ===========================================================================


@router.post(
    "/baseline-assessments",
    response_model=BaselineAssessmentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a baseline assessment",
)
async def create_baseline_assessment(
    data: BaselineAssessmentCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> BaselineAssessmentResponse:
    svc = BaselineAssessmentService(db)
    assessment = await svc.create_assessment(get_school_id(user), data.model_dump())
    return BaselineAssessmentResponse.model_validate(assessment)


@router.get(
    "/baseline-assessments",
    response_model=list[BaselineAssessmentResponse],
    summary="List baseline assessments",
)
async def list_baseline_assessments(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    academic_year_id: int | None = Query(None),
    grade_level: int | None = Query(None),
    subject_id: int | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[BaselineAssessmentResponse]:
    svc = BaselineAssessmentService(db)
    assessments = await svc.list_assessments(
        get_school_id(user),
        academic_year_id=academic_year_id,
        grade_level=grade_level,
        subject_id=subject_id,
        offset=offset,
        limit=limit,
    )
    return [BaselineAssessmentResponse.model_validate(a) for a in assessments]


@router.get(
    "/baseline-assessments/{assessment_id}",
    response_model=BaselineAssessmentResponse,
    summary="Get a baseline assessment by ID",
)
async def get_baseline_assessment(
    assessment_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> BaselineAssessmentResponse:
    svc = BaselineAssessmentService(db)
    assessment = await svc.get_assessment(assessment_id, get_school_id(user))
    return BaselineAssessmentResponse.model_validate(assessment)


@router.patch(
    "/baseline-assessments/{assessment_id}",
    response_model=BaselineAssessmentResponse,
    summary="Update a baseline assessment",
)
async def update_baseline_assessment(
    assessment_id: int,
    data: BaselineAssessmentUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> BaselineAssessmentResponse:
    svc = BaselineAssessmentService(db)
    assessment = await svc.update_assessment(
        assessment_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return BaselineAssessmentResponse.model_validate(assessment)


@router.delete(
    "/baseline-assessments/{assessment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a baseline assessment",
)
async def delete_baseline_assessment(
    assessment_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = BaselineAssessmentService(db)
    await svc.delete_assessment(assessment_id, get_school_id(user))


# ===========================================================================
# 22. BASELINE ASSESSMENT SCORES
# ===========================================================================


@router.post(
    "/baseline-scores",
    response_model=BaselineAssessmentScoreResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a baseline score",
)
async def create_baseline_score(
    data: BaselineAssessmentScoreCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> BaselineAssessmentScoreResponse:
    svc = BaselineAssessmentScoreService(db)
    score = await svc.create_score(get_school_id(user), data.model_dump())
    return BaselineAssessmentScoreResponse.model_validate(score)


@router.get(
    "/baseline-assessments/{baseline_id}/scores",
    response_model=list[BaselineAssessmentScoreResponse],
    summary="List scores for a baseline assessment",
)
async def list_baseline_scores(
    baseline_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    student_id: int | None = Query(None),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[BaselineAssessmentScoreResponse]:
    svc = BaselineAssessmentScoreService(db)
    scores = await svc.list_by_baseline(
        get_school_id(user),
        baseline_id,
        student_id=student_id,
        offset=offset,
        limit=limit,
    )
    return [BaselineAssessmentScoreResponse.model_validate(s) for s in scores]


@router.get(
    "/baseline-scores/{score_id}",
    response_model=BaselineAssessmentScoreResponse,
    summary="Get a baseline score by ID",
)
async def get_baseline_score(
    score_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> BaselineAssessmentScoreResponse:
    svc = BaselineAssessmentScoreService(db)
    score = await svc.get_score(score_id, get_school_id(user))
    return BaselineAssessmentScoreResponse.model_validate(score)


@router.patch(
    "/baseline-scores/{score_id}",
    response_model=BaselineAssessmentScoreResponse,
    summary="Update a baseline score",
)
async def update_baseline_score(
    score_id: int,
    data: BaselineAssessmentScoreUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> BaselineAssessmentScoreResponse:
    svc = BaselineAssessmentScoreService(db)
    score = await svc.update_score(
        score_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return BaselineAssessmentScoreResponse.model_validate(score)


@router.delete(
    "/baseline-scores/{score_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a baseline score",
)
async def delete_baseline_score(
    score_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = BaselineAssessmentScoreService(db)
    await svc.delete_score(score_id, get_school_id(user))


@router.post(
    "/baseline-assessments/{baseline_id}/scores/bulk",
    response_model=list[BaselineAssessmentScoreResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Bulk create baseline scores",
)
async def bulk_create_baseline_scores(
    baseline_id: int,
    data: BaselineScoreBulkCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> list[BaselineAssessmentScoreResponse]:
    svc = BaselineAssessmentScoreService(db)
    scores = await svc.bulk_create_scores(
        get_school_id(user),
        baseline_id,
        [s.model_dump() for s in data.scores],
    )
    return [BaselineAssessmentScoreResponse.model_validate(s) for s in scores]


@router.get(
    "/baseline-assessments/{baseline_id}/proficiency-distribution",
    response_model=ProficiencyDistributionResponse,
    summary="Get proficiency distribution for a baseline assessment",
)
async def get_baseline_proficiency_distribution(
    baseline_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> ProficiencyDistributionResponse:
    svc = BaselineAssessmentScoreService(db)
    distribution = await svc.get_proficiency_distribution(
        get_school_id(user), baseline_id,
    )
    return ProficiencyDistributionResponse.model_validate(distribution)


# ===========================================================================
# 23. CO-SCHOLASTIC AREAS
# ===========================================================================


@router.post(
    "/co-scholastic-areas",
    response_model=CoScholasticAreaResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a co-scholastic area",
)
async def create_co_scholastic_area(
    data: CoScholasticAreaCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> CoScholasticAreaResponse:
    svc = CoScholasticAreaService(db)
    area = await svc.create_area(get_school_id(user), data.model_dump())
    return CoScholasticAreaResponse.model_validate(area)


@router.get(
    "/co-scholastic-areas",
    response_model=list[CoScholasticAreaResponse],
    summary="List co-scholastic areas",
)
async def list_co_scholastic_areas(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    academic_year_id: int | None = Query(None),
    area_type: str | None = Query(None, max_length=50),
    is_active: bool | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[CoScholasticAreaResponse]:
    svc = CoScholasticAreaService(db)
    areas = await svc.list_areas(
        get_school_id(user),
        academic_year_id=academic_year_id,
        area_type=area_type,
        is_active=is_active,
        offset=offset,
        limit=limit,
    )
    return [CoScholasticAreaResponse.model_validate(a) for a in areas]


@router.get(
    "/co-scholastic-areas/{area_id}",
    response_model=CoScholasticAreaResponse,
    summary="Get a co-scholastic area by ID",
)
async def get_co_scholastic_area(
    area_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> CoScholasticAreaResponse:
    svc = CoScholasticAreaService(db)
    area = await svc.get_area(area_id, get_school_id(user))
    return CoScholasticAreaResponse.model_validate(area)


@router.patch(
    "/co-scholastic-areas/{area_id}",
    response_model=CoScholasticAreaResponse,
    summary="Update a co-scholastic area",
)
async def update_co_scholastic_area(
    area_id: int,
    data: CoScholasticAreaUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> CoScholasticAreaResponse:
    svc = CoScholasticAreaService(db)
    area = await svc.update_area(
        area_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return CoScholasticAreaResponse.model_validate(area)


@router.delete(
    "/co-scholastic-areas/{area_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a co-scholastic area",
)
async def delete_co_scholastic_area(
    area_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = CoScholasticAreaService(db)
    await svc.delete_area(area_id, get_school_id(user))


# ===========================================================================
# 24. CO-SCHOLASTIC GRADES
# ===========================================================================


@router.post(
    "/co-scholastic-grades",
    response_model=CoScholasticGradeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a co-scholastic grade",
)
async def create_co_scholastic_grade(
    data: CoScholasticGradeCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> CoScholasticGradeResponse:
    svc = CoScholasticGradeService(db)
    grade = await svc.create_grade(get_school_id(user), data.model_dump())
    return CoScholasticGradeResponse.model_validate(grade)


@router.get(
    "/students/{student_id}/co-scholastic-grades",
    response_model=list[CoScholasticGradeResponse],
    summary="List co-scholastic grades for a student",
)
async def list_student_co_scholastic_grades(
    student_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    academic_year_id: int | None = Query(None),
    exam_id: int | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[CoScholasticGradeResponse]:
    svc = CoScholasticGradeService(db)
    grades = await svc.list_by_student(
        get_school_id(user),
        student_id,
        academic_year_id=academic_year_id,
        exam_id=exam_id,
        offset=offset,
        limit=limit,
    )
    return [CoScholasticGradeResponse.model_validate(g) for g in grades]


@router.get(
    "/exams/{exam_id}/co-scholastic-grades",
    response_model=list[CoScholasticGradeResponse],
    summary="List co-scholastic grades for an exam",
)
async def list_exam_co_scholastic_grades(
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    area_id: int | None = Query(None),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[CoScholasticGradeResponse]:
    svc = CoScholasticGradeService(db)
    grades = await svc.list_by_exam(
        get_school_id(user),
        exam_id,
        area_id=area_id,
        offset=offset,
        limit=limit,
    )
    return [CoScholasticGradeResponse.model_validate(g) for g in grades]


@router.get(
    "/co-scholastic-grades/{grade_id}",
    response_model=CoScholasticGradeResponse,
    summary="Get a co-scholastic grade by ID",
)
async def get_co_scholastic_grade(
    grade_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> CoScholasticGradeResponse:
    svc = CoScholasticGradeService(db)
    grade = await svc.get_grade(grade_id, get_school_id(user))
    return CoScholasticGradeResponse.model_validate(grade)


@router.patch(
    "/co-scholastic-grades/{grade_id}",
    response_model=CoScholasticGradeResponse,
    summary="Update a co-scholastic grade",
)
async def update_co_scholastic_grade(
    grade_id: int,
    data: CoScholasticGradeUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> CoScholasticGradeResponse:
    svc = CoScholasticGradeService(db)
    grade = await svc.update_grade(
        grade_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return CoScholasticGradeResponse.model_validate(grade)


@router.delete(
    "/co-scholastic-grades/{grade_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a co-scholastic grade",
)
async def delete_co_scholastic_grade(
    grade_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = CoScholasticGradeService(db)
    await svc.delete_grade(grade_id, get_school_id(user))


@router.post(
    "/co-scholastic-grades/bulk",
    response_model=list[CoScholasticGradeResponse],
    status_code=status.HTTP_201_CREATED,
)
async def bulk_create_co_scholastic_grades(
    data: CoScholasticGradeBulkCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> list[CoScholasticGradeResponse]:

    svc = CoScholasticGradeService(db)
    grades = await svc.bulk_create_grades(
        get_school_id(user),
        data,   # ✅ FIXED
    )
    
    return [
        CoScholasticGradeResponse.model_validate(g)
        for g in grades
    ]
# ===========================================================================
# 25. REPORT CARD TEMPLATES
# ===========================================================================


@router.post(
    "/report-card-templates",
    response_model=ReportCardTemplateResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a report card template",
)
async def create_report_card_template(
    data: ReportCardTemplateCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ReportCardTemplateResponse:
    svc = ReportCardTemplateService(db)
    template = await svc.create_template(get_school_id(user), data.model_dump())
    return ReportCardTemplateResponse.model_validate(template)


@router.get(
    "/report-card-templates",
    response_model=list[ReportCardTemplateResponse],
    summary="List report card templates",
)
async def list_report_card_templates(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    is_active: bool | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[ReportCardTemplateResponse]:
    svc = ReportCardTemplateService(db)
    templates = await svc.list_templates(
        get_school_id(user), is_active=is_active, offset=offset, limit=limit,
    )
    return [ReportCardTemplateResponse.model_validate(t) for t in templates]


@router.get(
    "/report-card-templates/default",
    response_model=ReportCardTemplateResponse,
    summary="Get the default report card template",
)
async def get_default_report_card_template(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> ReportCardTemplateResponse:
    svc = ReportCardTemplateService(db)
    template = await svc.get_default_template(get_school_id(user))
    return ReportCardTemplateResponse.model_validate(template)


@router.get(
    "/report-card-templates/{template_id}",
    response_model=ReportCardTemplateResponse,
    summary="Get a report card template by ID",
)
async def get_report_card_template(
    template_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> ReportCardTemplateResponse:
    svc = ReportCardTemplateService(db)
    template = await svc.get_template(template_id, get_school_id(user))
    return ReportCardTemplateResponse.model_validate(template)


@router.patch(
    "/report-card-templates/{template_id}",
    response_model=ReportCardTemplateResponse,
    summary="Update a report card template",
)
async def update_report_card_template(
    template_id: int,
    data: ReportCardTemplateUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ReportCardTemplateResponse:
    svc = ReportCardTemplateService(db)
    template = await svc.update_template(
        template_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return ReportCardTemplateResponse.model_validate(template)


@router.post(
    "/report-card-templates/{template_id}/set-default",
    response_model=ReportCardTemplateResponse,
    summary="Set a report card template as default",
)
async def set_default_report_card_template(
    template_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ReportCardTemplateResponse:
    svc = ReportCardTemplateService(db)
    template = await svc.set_default(template_id, get_school_id(user))
    return ReportCardTemplateResponse.model_validate(template)


@router.delete(
    "/report-card-templates/{template_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a report card template",
)
async def delete_report_card_template(
    template_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = ReportCardTemplateService(db)
    await svc.delete_template(template_id, get_school_id(user))


# ===========================================================================
# 26. STUDENT REPORT CARDS
# ===========================================================================


@router.post(
    "/report-cards",
    response_model=StudentReportCardResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a student report card",
)
async def create_report_card(
    data: StudentReportCardCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> StudentReportCardResponse:
    svc = StudentReportCardService(db)
    report = await svc.create_report(get_school_id(user), data.model_dump())
    return StudentReportCardResponse.model_validate(report)


@router.get(
    "/report-cards/{report_id}",
    response_model=StudentReportCardResponse,
    summary="Get a report card by ID",
)
async def get_report_card(
    report_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> StudentReportCardResponse:
    svc = StudentReportCardService(db)
    report = await svc.get_report(report_id, get_school_id(user))
    return StudentReportCardResponse.model_validate(report)


@router.get(
    "/students/{student_id}/exams/{exam_id}/report-card",
    response_model=StudentReportCardResponse,
    summary="Get a student's report card for an exam",
)
async def get_student_exam_report_card(
    student_id: int,
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> StudentReportCardResponse:
    svc = StudentReportCardService(db)
    report = await svc.get_by_student_exam(get_school_id(user), student_id, exam_id)
    return StudentReportCardResponse.model_validate(report)


@router.get(
    "/students/{student_id}/report-cards",
    response_model=list[StudentReportCardResponse],
    summary="List report cards for a student",
)
async def list_student_report_cards(
    student_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    academic_year_id: int | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> list[StudentReportCardResponse]:
    svc = StudentReportCardService(db)
    reports = await svc.list_by_student(
        get_school_id(user),
        student_id,
        academic_year_id=academic_year_id,
        offset=offset,
        limit=limit,
    )
    return [StudentReportCardResponse.model_validate(r) for r in reports]


@router.get(
    "/classes/{class_id}/exams/{exam_id}/report-cards",
    response_model=list[StudentReportCardResponse],
    summary="List report cards for a class and exam",
)
async def list_class_exam_report_cards(
    class_id: int,
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
    is_published: bool | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[StudentReportCardResponse]:
    svc = StudentReportCardService(db)
    reports = await svc.list_by_class_exam(
        get_school_id(user),
        class_id,
        exam_id,
        is_published=is_published,
        offset=offset,
        limit=limit,
    )
    return [StudentReportCardResponse.model_validate(r) for r in reports]


@router.patch(
    "/report-cards/{report_id}",
    response_model=StudentReportCardResponse,
    summary="Update a report card",
)
async def update_report_card(
    report_id: int,
    data: StudentReportCardUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> StudentReportCardResponse:
    svc = StudentReportCardService(db)
    report = await svc.update_report(
        report_id, get_school_id(user), data.model_dump(exclude_unset=True),
    )
    return StudentReportCardResponse.model_validate(report)


@router.post(
    "/classes/{class_id}/exams/{exam_id}/report-cards/publish",
    response_model=PublishBatchResponse,
    summary="Publish all report cards for a class and exam",
)
async def publish_report_cards_batch(
    class_id: int,
    exam_id: int,
    data: PublishBatchRequest,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> PublishBatchResponse:
    svc = StudentReportCardService(db)
    count = await svc.publish_batch(
        get_school_id(user), class_id, exam_id, data.published_by,
    )
    return PublishBatchResponse(published=count)


@router.post(
    "/classes/{class_id}/exams/{exam_id}/report-cards/compute-ranks",
    response_model=RankComputeResponse,
    summary="Compute ranks for report cards",
)
async def compute_report_card_ranks(
    class_id: int,
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> RankComputeResponse:
    svc = StudentReportCardService(db)
    count = await svc.compute_ranks(get_school_id(user), class_id, exam_id)
    return RankComputeResponse(ranked=count)


@router.delete(
    "/report-cards/{report_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a report card",
)
async def delete_report_card(
    report_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = StudentReportCardService(db)
    await svc.delete_report(report_id, get_school_id(user))


# ===========================================================================
# ═══════════════════════════════════════════════════════════════════════════
#  ACADEMIC ENGINE — NEW DOMAIN-SERVICE BACKED ENDPOINTS
# ═══════════════════════════════════════════════════════════════════════════
# ===========================================================================

# ---------------------------------------------------------------------------
# Engine imports: domain services + engine schemas
# ---------------------------------------------------------------------------
from app.modules.academic.domain_services import (
    AssessmentPlanService,
    ClassAssessmentConfigService,
    SubjectExamComponentService,
    ExamSubjectScopeService,
    FoundationalSkillEntryService,
    ReportCardRendererService,
)
from app.modules.academic.schemas import (
    # Assessment presets
    AssessmentPresetResponse,
    ApplyPresetRequest,
    ApplyPresetResponse,
    AssessmentPlanAssignmentResponse,
    # Class assessment config
    ClassAssessmentConfigCreate,
    ClassAssessmentConfigUpdate,
    ClassAssessmentConfigResponse,
    # Subject exam components
    SubjectExamComponentCreate,
    SubjectExamComponentUpdate,
    SubjectExamComponentResponse,
    # Exam subject scope
    ExamSubjectScopeResponse,
    ExamSubjectScopeWithNames,
    # Foundational skills
    FoundationalSkillBulkCreate,
    FoundationalSkillEntryResponse,
    StudentSkillReport,
    # Engine report card
    ReportCardResponse,
)


# ===========================================================================
# 27. ASSESSMENT PLAN PRESETS
# ===========================================================================


@router.get(
    "/presets",
    response_model=list[AssessmentPresetResponse],
    summary="List all available assessment plan presets",
    description="Returns static preset definitions — no DB access required.",
)
async def list_assessment_presets(
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> list[AssessmentPresetResponse]:
    svc = AssessmentPlanService(db)
    return svc.list_available_presets()


@router.post(
    "/presets/apply",
    response_model=ApplyPresetResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Apply an assessment plan preset to a school + academic year",
    description=(
        "Materialises preset exam types and records the assignment. "
        "Idempotent for exam types; raises if a plan is already active."
    ),
)
async def apply_assessment_preset(
    data: ApplyPresetRequest,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ApplyPresetResponse:
    svc = AssessmentPlanService(db)
    return await svc.apply_preset(
        school_id=get_school_id(user),
        academic_year_id=data.academic_year_id,
        preset_code=data.preset_code,
        applied_by_user_id=user.user_id,
    )


@router.get(
    "/presets/current",
    response_model=AssessmentPlanAssignmentResponse,
    summary="Get the active assessment plan for a school + academic year",
)
async def get_current_assessment_plan(
    academic_year_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> AssessmentPlanAssignmentResponse:
    svc = AssessmentPlanService(db)
    return await svc.get_current_plan(
        school_id=get_school_id(user),
        academic_year_id=academic_year_id,
    )


@router.delete(
    "/presets/current",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove (deactivate) the active assessment plan",
)
async def remove_current_assessment_plan(
    academic_year_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = AssessmentPlanService(db)
    await svc.remove_plan(
        school_id=get_school_id(user),
        academic_year_id=academic_year_id,
    )


# ===========================================================================
# 28. CLASS ASSESSMENT CONFIGURATION
# ===========================================================================


@router.post(
    "/configs/assessment",
    response_model=ClassAssessmentConfigResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a class assessment config",
    description="Define grading mode, grading scale, and display preferences for a grade range.",
)
async def create_assessment_config(
    data: ClassAssessmentConfigCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ClassAssessmentConfigResponse:
    svc = ClassAssessmentConfigService(db)
    return await svc.create_config(
        school_id=get_school_id(user),
        data=data,
    )


@router.get(
    "/configs/assessment",
    response_model=list[ClassAssessmentConfigResponse],
    summary="List class assessment configs",
)
async def list_assessment_configs(
    academic_year_id: int = Query(...),
    grading_mode: str | None = Query(None, max_length=50),
    is_active: bool | None = Query(True),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> list[ClassAssessmentConfigResponse]:
    svc = ClassAssessmentConfigService(db)
    return await svc.list_configs(
        school_id=get_school_id(user),
        academic_year_id=academic_year_id,
        grading_mode=grading_mode,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/configs/assessment/resolve",
    response_model=ClassAssessmentConfigResponse,
    summary="Resolve effective config for a grade level",
    description="Returns the highest-priority config matching the given grade scope.",
)
async def resolve_assessment_config(
    academic_year_id: int = Query(...),
    grade_level: int = Query(..., ge=0, le=14),
    class_id: int | None = Query(None),
    subject_id: int | None = Query(None),
    exam_type_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> ClassAssessmentConfigResponse:
    svc = ClassAssessmentConfigService(db)
    return await svc.resolve_config(
        school_id=get_school_id(user),
        academic_year_id=academic_year_id,
        grade_level=grade_level,
        class_id=class_id,
        subject_id=subject_id,
        exam_type_id=exam_type_id,
    )


@router.post(
    "/configs/assessment/apply-preset",
    response_model=list[ClassAssessmentConfigResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Apply a grade-group config preset",
    description="Bulk-creates configs for standard grade groups (e.g., primary, middle, secondary).",
)
async def apply_assessment_config_preset(
    academic_year_id: int = Query(...),
    preset_code: str = Query(...),
    grading_scale_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> list[ClassAssessmentConfigResponse]:
    svc = ClassAssessmentConfigService(db)
    return await svc.apply_config_preset(
        school_id=get_school_id(user),
        academic_year_id=academic_year_id,
        preset_code=preset_code,
        grading_scale_id=grading_scale_id,
    )


@router.patch(
    "/configs/assessment/{config_id}",
    response_model=ClassAssessmentConfigResponse,
    summary="Update a class assessment config",
)
async def update_assessment_config(
    config_id: int,
    data: ClassAssessmentConfigUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ClassAssessmentConfigResponse:
    svc = ClassAssessmentConfigService(db)
    return await svc.update_config(
        config_id=config_id,
        school_id=get_school_id(user),
        updates=data.model_dump(exclude_unset=True),
    )


@router.delete(
    "/configs/assessment/{config_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a class assessment config",
)
async def delete_assessment_config(
    config_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = ClassAssessmentConfigService(db)
    await svc.delete_config(config_id=config_id, school_id=get_school_id(user))


# ===========================================================================
# 29. SUBJECT EXAM COMPONENTS
# ===========================================================================


@router.post(
    "/subjects/{subject_id}/components",
    response_model=SubjectExamComponentResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a subject exam component",
    description="Define a marks breakdown component (e.g., Theory, Practical) for a subject.",
)
async def create_subject_component(
    subject_id: int,
    data: SubjectExamComponentCreate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> SubjectExamComponentResponse:
    if data.subject_id != subject_id:
        from app.core.exceptions import InvalidDataError
        raise InvalidDataError(
            "subject_id in path does not match request body.",
        )
    svc = SubjectExamComponentService(db)
    return await svc.create_component(
        school_id=get_school_id(user),
        data=data,
    )


@router.get(
    "/subjects/{subject_id}/components",
    response_model=list[SubjectExamComponentResponse],
    summary="List all components for a subject",
)
async def list_subject_components(
    subject_id: int,
    is_active: bool | None = Query(True),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> list[SubjectExamComponentResponse]:
    svc = SubjectExamComponentService(db)
    return await svc.list_components(
        school_id=get_school_id(user),
        subject_id=subject_id,
        is_active=is_active,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/subjects/{subject_id}/components/resolve",
    response_model=list[SubjectExamComponentResponse],
    summary="Resolve components for a subject + grade (with fallback)",
    description=(
        "Uses the fallback lookup chain: "
        "1) exam-type-specific, 2) subject defaults, 3) empty list."
    ),
)
async def resolve_subject_components(
    subject_id: int,
    grade_level: int = Query(..., ge=0, le=14),
    exam_type_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> list[SubjectExamComponentResponse]:
    svc = SubjectExamComponentService(db)
    return await svc.get_components_for_context(
        school_id=get_school_id(user),
        subject_id=subject_id,
        grade_level=grade_level,
        exam_type_id=exam_type_id,
    )


@router.post(
    "/subjects/{subject_id}/components/apply-preset",
    response_model=list[SubjectExamComponentResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Apply a component preset to a subject",
    description="Bulk-creates standard components (e.g., theory_practical_70_30). Idempotent.",
)
async def apply_component_preset(
    subject_id: int,
    preset_name: str = Query(...),
    exam_type_id: int | None = Query(None),
    grade_level_min: int = Query(1, ge=0),
    grade_level_max: int = Query(12, ge=0),
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> list[SubjectExamComponentResponse]:
    svc = SubjectExamComponentService(db)
    return await svc.apply_component_preset(
        school_id=get_school_id(user),
        subject_id=subject_id,
        preset_name=preset_name,
        exam_type_id=exam_type_id,
        grade_level_min=grade_level_min,
        grade_level_max=grade_level_max,
    )


@router.patch(
    "/components/{component_id}",
    response_model=SubjectExamComponentResponse,
    summary="Update a subject exam component",
)
async def update_subject_component(
    component_id: int,
    data: SubjectExamComponentUpdate,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> SubjectExamComponentResponse:
    svc = SubjectExamComponentService(db)
    return await svc.update_component(
        component_id=component_id,
        school_id=get_school_id(user),
        updates=data.model_dump(exclude_unset=True),
    )


@router.delete(
    "/components/{component_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a subject exam component",
)
async def delete_subject_component(
    component_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> None:
    svc = SubjectExamComponentService(db)
    await svc.delete_component(
        component_id=component_id,
        school_id=get_school_id(user),
    )


# ===========================================================================
# 30. EXAM SUBJECT SCOPE
# ===========================================================================


@router.get(
    "/exams/{exam_id}/classes/{class_id}/scope",
    response_model=list[ExamSubjectScopeResponse],
    summary="List subjects in scope for marks entry (admin view)",
    description="Returns all expected subject+class combinations for an exam.",
)
async def list_exam_subject_scope(
    exam_id: int,
    class_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> list[ExamSubjectScopeResponse]:
    svc = ExamSubjectScopeService(db)
    return await svc.list_scope_for_exam_class(
        school_id=get_school_id(user),
        exam_id=exam_id,
        class_id=class_id,
    )


@router.get(
    "/exams/{exam_id}/classes/{class_id}/scope/teacher/{teacher_id}",
    response_model=list[ExamSubjectScopeWithNames],
    summary="Get teacher's marks entry sheet",
    description="Filtered scope showing only subjects assigned to the specified teacher.",
)
async def get_teacher_entry_sheet(
    exam_id: int,
    class_id: int,
    teacher_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> list[ExamSubjectScopeWithNames]:
    svc = ExamSubjectScopeService(db)
    return await svc.get_entry_sheet_for_teacher(
        school_id=get_school_id(user),
        exam_id=exam_id,
        class_id=class_id,
        teacher_id=teacher_id,
    )


@router.post(
    "/exam-scope/{scope_id}/deactivate",
    response_model=ExamSubjectScopeResponse,
    summary="Deactivate an exam subject scope entry",
    description="Removes a subject from the expected marks entry scope — admin only.",
)
async def deactivate_exam_scope_entry(
    scope_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_admin),
) -> ExamSubjectScopeResponse:
    svc = ExamSubjectScopeService(db)
    return await svc.deactivate_scope_entry(
        scope_id=scope_id,
        school_id=get_school_id(user),
    )


# ===========================================================================
# 31. FOUNDATIONAL SKILLS (PRE-PRIMARY)
# ===========================================================================


@router.post(
    "/skills/bulk",
    response_model=list[FoundationalSkillEntryResponse],
    status_code=status.HTTP_201_CREATED,
    summary="Bulk upsert skill entries for pre-primary students",
    description=(
        "Creates or updates skill assessment entries. "
        "Validates RUBRIC assessment mode for the grade level."
    ),
)
async def bulk_upsert_skill_entries(
    data: FoundationalSkillBulkCreate,
    grade_level: int | None = Query(None, ge=0, le=3),
    academic_year_id: int | None = Query(None),
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_teacher),
) -> list[FoundationalSkillEntryResponse]:
    svc = FoundationalSkillEntryService(db)
    return await svc.bulk_upsert_entries(
        school_id=get_school_id(user),
        data=data,
        grade_level=grade_level,
        academic_year_id=academic_year_id,
    )


@router.get(
    "/skills/students/{student_id}/exams/{exam_id}",
    response_model=StudentSkillReport,
    summary="Get skill assessment card for a student + exam",
    description="Returns skill entries grouped by domain — feeds into pre-primary report cards.",
)
async def get_student_skill_report(
    student_id: int,
    exam_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> StudentSkillReport:
    svc = FoundationalSkillEntryService(db)
    return await svc.get_assessment_card_data(
        school_id=get_school_id(user),
        student_id=student_id,
        exam_id=exam_id,
    )


@router.get(
    "/skills/students/{student_id}/year/{academic_year_id}",
    response_model=list[FoundationalSkillEntryResponse],
    summary="List all skill entries for a student across a full academic year",
)
async def list_student_skills_by_year(
    student_id: int,
    academic_year_id: int,
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> list[FoundationalSkillEntryResponse]:
    svc = FoundationalSkillEntryService(db)
    return await svc.list_by_student_year(
        school_id=get_school_id(user),
        student_id=student_id,
        academic_year_id=academic_year_id,
    )


# ===========================================================================
# 32. REPORT CARD ENGINE — GENERATE (PRODUCT CORE)
# ===========================================================================


@router.get(
    "/report-cards/generate",
    response_model=ReportCardResponse,
    summary="Generate a complete report card (read-only computation)",
    description=(
        "Orchestrates marks, components, grading, co-scholastic data, and "
        "attendance to produce a fully structured report card response. "
        "This endpoint NEVER writes to the database."
    ),
)
async def generate_report_card(
    student_id: int = Query(...),
    exam_id: int = Query(...),
    db: AsyncSession = Depends(get_db),
    user: JwtUserClaims = Depends(get_academic_staff),
) -> ReportCardResponse:
    svc = ReportCardRendererService(db)
    return await svc.generate_report_card_data(
        school_id=get_school_id(user),
        student_id=student_id,
        exam_id=exam_id,
        user_role=user.role,
    )