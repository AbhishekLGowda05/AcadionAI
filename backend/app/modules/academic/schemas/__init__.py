"""
Academic Module — Pydantic Schemas (API Contracts)

Re-exports for all academic request/response schemas.

Organized by layer:
  - Phase 1–5: Entity CRUD schemas (existing)
  - Engine Layer: Component-based marks, report cards, presets, authorization
  - New Model Schemas: Assessment config, components, scope, skills, plans
"""

# ── Phase 1 — Academic Structure ───────────────────────────────────────

from app.modules.academic.schemas.streams import (
    StreamCreate,
    StreamUpdate,
    StreamResponse,
)
from app.modules.academic.schemas.subjects import (
    SubjectCreate,
    SubjectUpdate,
    SubjectResponse,
    SubjectBulkCreate,
    SubjectClassResponse,
)
from app.modules.academic.schemas.stream_subjects import (
    StreamSubjectCreate,
    StreamSubjectResponse,
)
from app.modules.academic.schemas.classes import (
    ClassCreate,
    ClassUpdate,
    ClassResponse,
    ClassStudentResponse,
    ClassSummaryResponse,
    ClassBulkCreate,
    AssignClassTeacherRequest,
)
from app.modules.academic.schemas.class_subjects import (
    ClassSubjectCreate,
    ClassSubjectUpdate,
    ClassSubjectResponse,
)
from app.modules.academic.schemas.class_periods import (
    ClassPeriodCreate,
    ClassPeriodUpdate,
    ClassPeriodResponse,
)

# ── Phase 2 — Curriculum & Teaching ────────────────────────────────────

from app.modules.academic.schemas.curriculum_structure import (
    CurriculumStructureCreate,
    CurriculumStructureUpdate,
    CurriculumStructureResponse,
)
from app.modules.academic.schemas.teaching_plan_templates import (
    TeachingPlanTemplateCreate,
    TeachingPlanTemplateUpdate,
    TeachingPlanTemplateResponse,
)
from app.modules.academic.schemas.teaching_plans import (
    TeachingPlanCreate,
    TeachingPlanUpdate,
    TeachingPlanResponse,
)
from app.modules.academic.schemas.syllabus_coverage import (
    SyllabusCoverageCreate,
    SyllabusCoverageUpdate,
    SyllabusCoverageResponse,
    SyllabusCoverageSummary,
)

# ── Phase 3 — Exams, Marks, & Grading ─────────────────────────────────

from app.modules.academic.schemas.exam_types import (
    ExamTypeCreate,
    ExamTypeUpdate,
    ExamTypeResponse,
    AssessmentCategory,
)
from app.modules.academic.schemas.exams import (
    ExamCreate,
    ExamUpdate,
    ExamResponse,
    ExamKPIResponse,
    MarksStatusResponse,
    RanklistEntryResponse,
)
from app.modules.academic.schemas.exam_class_mapping import (
    ExamClassMappingCreate,
    ExamClassMappingResponse,
)
from app.modules.academic.schemas.marks import (
    MarkCreate,
    MarkUpdate,
    MarkResponse,
    MarkBulkEntry,
    MarkBulkEntryList,
    SubjectStatisticsResponse,
    MarksKPIResponse,
    ClassPerformanceBarItem,
    ClassPerformanceBarResponse,
    StudentProgressionItem,
    StudentProgressionResponse,
    SubjectTrendItem,
    SubjectTrendResponse,
    StudentExamMarksResponse,
)
from app.modules.academic.schemas.grading_scales import (
    GradingScaleCreate,
    GradingScaleUpdate,
    GradingScaleResponse,
    ScaleType,
)
from app.modules.academic.schemas.grade_definitions import (
    GradeDefinitionCreate,
    GradeDefinitionUpdate,
    GradeDefinitionResponse,
)

# ── Phase 4 — Objective Exams ──────────────────────────────────────────

from app.modules.academic.schemas.question_bank import (
    QuestionBankCreate,
    QuestionBankUpdate,
    QuestionBankResponse,
    QuestionBankBulkCreate,
)
from app.modules.academic.schemas.objective_exams import (
    ObjectiveExamCreate,
    ObjectiveExamUpdate,
    ObjectiveExamResponse,
)
from app.modules.academic.schemas.objective_exam_questions import (
    ObjectiveExamQuestionCreate,
    ObjectiveExamQuestionResponse,
    ObjectiveExamQuestionBulkCreate,
)
from app.modules.academic.schemas.student_objective_answers import (
    StudentObjectiveAnswerCreate,
    StudentObjectiveAnswerResponse,
    StudentObjectiveAnswerSingle,
    StudentObjectiveAnswerBulkCreate,
    CorrectnessSummaryResponse,
)
from app.modules.academic.schemas.objective_exam_results import (
    ObjectiveExamResultCreate,
    ObjectiveExamResultResponse,
)

# ── Phase 5 — Assessments & Report Cards ──────────────────────────────

from app.modules.academic.schemas.baseline_assessments import (
    BaselineAssessmentCreate,
    BaselineAssessmentUpdate,
    BaselineAssessmentResponse,
)
from app.modules.academic.schemas.baseline_assessment_scores import (
    BaselineAssessmentScoreCreate,
    BaselineAssessmentScoreUpdate,
    BaselineAssessmentScoreResponse,
    BaselineScoreBulkEntry,
    BaselineScoreBulkCreate,
    ProficiencyDistributionResponse,
    ProficiencyLevel,
)
from app.modules.academic.schemas.co_scholastic_areas import (
    CoScholasticAreaCreate,
    CoScholasticAreaUpdate,
    CoScholasticAreaResponse,
    AreaType,
)
from app.modules.academic.schemas.co_scholastic_grades import (
    CoScholasticGradeCreate,
    CoScholasticGradeUpdate,
    CoScholasticGradeResponse,
    CoScholasticGradeBulkEntry,
    CoScholasticGradeBulkCreate,
)
from app.modules.academic.schemas.report_card_templates import (
    ReportCardTemplateCreate,
    ReportCardTemplateUpdate,
    ReportCardTemplateResponse,
    GradingDisplayType,
)
from app.modules.academic.schemas.student_report_cards import (
    StudentReportCardCreate,
    StudentReportCardUpdate,
    StudentReportCardResponse,
    PublishBatchRequest,
)

# ── NEW: Subject Exam Components ──────────────────────────────────────

from app.modules.academic.schemas.subject_exam_components import (
    ComponentType,
    AggregationStrategy,
    SubjectExamComponentCreate,
    SubjectExamComponentUpdate,
    SubjectExamComponentResponse,
    SubjectExamComponentBulkCreate,
)

# ── NEW: Class Assessment Config ──────────────────────────────────────

from app.modules.academic.schemas.class_assessment_config import (
    GradingMode,
    ClassAssessmentConfigCreate,
    ClassAssessmentConfigUpdate,
    ClassAssessmentConfigResponse,
    ClassAssessmentConfigBulkCreate,
)

# ── NEW: Exam Subject Scope ──────────────────────────────────────────

from app.modules.academic.schemas.exam_subject_scope import (
    ExamSubjectScopeCreate,
    ExamSubjectScopeUpdate,
    ExamSubjectScopeResponse,
    ExamSubjectScopeWithNames,
    ExamScopeClassResponse,
)

# ── NEW: Foundational Skill Entries ──────────────────────────────────

from app.modules.academic.schemas.foundational_skill_entries import (
    SkillRating,
    FoundationalSkillEntryCreate,
    FoundationalSkillEntryUpdate,
    FoundationalSkillEntryResponse,
    FoundationalSkillBulkEntry,
    FoundationalSkillBulkCreate,
    SkillDomainGroup,
    StudentSkillReport,
)

# ── NEW: Assessment Plan Assignments ─────────────────────────────────

from app.modules.academic.schemas.assessment_plan_assignments import (
    AssessmentPlanAssignmentCreate,
    AssessmentPlanAssignmentResponse,
)

# ── NEW: Academic Engine Schemas (Computed / Aggregated) ─────────────

from app.modules.academic.schemas.engine import (
    # Component-based marks entry (input)
    ComponentMarkEntry,
    SubjectMarkEntry,
    BulkComponentMarksCreate,
    # Component-based marks response (output)
    ComponentMarkResponse,
    SubjectMarkResponse,
    StudentMarksheetResponse,
    ClassMarksheetResponse,
    # Report card computed responses
    CoScholasticEntry,
    AttendanceSummary,
    ReportCardRemarks,
    ReportCardResponse,
    AnnualReportResponse,
    # Assessment presets
    ExamTypePresetItem,
    AssessmentPresetResponse,
    ApplyPresetRequest,
    ApplyPresetResponse,
    # Teacher authorization
    TeacherSubjectAccessResponse,
    TeacherMarksEntryScope,
    # Pre-primary report card
    SkillAssessmentItem,
    SkillDomainReportEntry,
    PrePrimaryReportCardResponse,
)


__all__ = [
    # ── Phase 1: Academic Structure ──────────────────────────────
    "StreamCreate",
    "StreamUpdate",
    "StreamResponse",
    "SubjectCreate",
    "SubjectUpdate",
    "SubjectResponse",
    "SubjectBulkCreate",
    "SubjectClassResponse",
    "StreamSubjectCreate",
    "StreamSubjectResponse",
    "ClassCreate",
    "ClassUpdate",
    "ClassResponse",
    "ClassStudentResponse",
    "ClassSummaryResponse",
    "ClassBulkCreate",
    "AssignClassTeacherRequest",
    "ClassSubjectCreate",
    "ClassSubjectUpdate",
    "ClassSubjectResponse",
    "ClassPeriodCreate",
    "ClassPeriodUpdate",
    "ClassPeriodResponse",

    # ── Phase 2: Curriculum & Teaching ───────────────────────────
    "CurriculumStructureCreate",
    "CurriculumStructureUpdate",
    "CurriculumStructureResponse",
    "TeachingPlanTemplateCreate",
    "TeachingPlanTemplateUpdate",
    "TeachingPlanTemplateResponse",
    "TeachingPlanCreate",
    "TeachingPlanUpdate",
    "TeachingPlanResponse",
    "SyllabusCoverageCreate",
    "SyllabusCoverageUpdate",
    "SyllabusCoverageResponse",
    "SyllabusCoverageSummary",

    # ── Phase 3: Exams, Marks, & Grading ────────────────────────
    "AssessmentCategory",
    "ExamTypeCreate",
    "ExamTypeUpdate",
    "ExamTypeResponse",
    "ExamCreate",
    "ExamUpdate",
    "ExamResponse",
    "ExamKPIResponse",
    "MarksStatusResponse",
    "RanklistEntryResponse",
    "ExamClassMappingCreate",
    "ExamClassMappingResponse",
    "MarkCreate",
    "MarkUpdate",
    "MarkResponse",
    "MarkBulkEntry",
    "MarkBulkEntryList",
    "SubjectStatisticsResponse",
    "MarksKPIResponse",
    "ClassPerformanceBarItem",
    "ClassPerformanceBarResponse",
    "StudentProgressionItem",
    "StudentProgressionResponse",
    "SubjectTrendItem",
    "SubjectTrendResponse",
    "StudentExamMarksResponse",
    "ScaleType",
    "GradingScaleCreate",
    "GradingScaleUpdate",
    "GradingScaleResponse",
    "GradeDefinitionCreate",
    "GradeDefinitionUpdate",
    "GradeDefinitionResponse",

    # ── Phase 4: Objective Exams ────────────────────────────────
    "QuestionBankCreate",
    "QuestionBankUpdate",
    "QuestionBankResponse",
    "QuestionBankBulkCreate",
    "ObjectiveExamCreate",
    "ObjectiveExamUpdate",
    "ObjectiveExamResponse",
    "ObjectiveExamQuestionCreate",
    "ObjectiveExamQuestionResponse",
    "ObjectiveExamQuestionBulkCreate",
    "StudentObjectiveAnswerCreate",
    "StudentObjectiveAnswerResponse",
    "StudentObjectiveAnswerSingle",
    "StudentObjectiveAnswerBulkCreate",
    "CorrectnessSummaryResponse",
    "ObjectiveExamResultCreate",
    "ObjectiveExamResultResponse",

    # ── Phase 5: Assessments & Report Cards ─────────────────────
    "BaselineAssessmentCreate",
    "BaselineAssessmentUpdate",
    "BaselineAssessmentResponse",
    "BaselineAssessmentScoreCreate",
    "BaselineAssessmentScoreUpdate",
    "BaselineAssessmentScoreResponse",
    "BaselineScoreBulkEntry",
    "BaselineScoreBulkCreate",
    "ProficiencyDistributionResponse",
    "ProficiencyLevel",
    "AreaType",
    "CoScholasticAreaCreate",
    "CoScholasticAreaUpdate",
    "CoScholasticAreaResponse",
    "CoScholasticGradeCreate",
    "CoScholasticGradeUpdate",
    "CoScholasticGradeResponse",
    "CoScholasticGradeBulkEntry",
    "CoScholasticGradeBulkCreate",
    "GradingDisplayType",
    "ReportCardTemplateCreate",
    "ReportCardTemplateUpdate",
    "ReportCardTemplateResponse",
    "StudentReportCardCreate",
    "StudentReportCardUpdate",
    "StudentReportCardResponse",
    "PublishBatchRequest",

    # ── NEW: Subject Exam Components ────────────────────────────
    "ComponentType",
    "AggregationStrategy",
    "SubjectExamComponentCreate",
    "SubjectExamComponentUpdate",
    "SubjectExamComponentResponse",
    "SubjectExamComponentBulkCreate",

    # ── NEW: Class Assessment Config ────────────────────────────
    "GradingMode",
    "ClassAssessmentConfigCreate",
    "ClassAssessmentConfigUpdate",
    "ClassAssessmentConfigResponse",
    "ClassAssessmentConfigBulkCreate",

    # ── NEW: Exam Subject Scope ─────────────────────────────────
    "ExamSubjectScopeCreate",
    "ExamSubjectScopeUpdate",
    "ExamSubjectScopeResponse",
    "ExamSubjectScopeWithNames",
    "ExamScopeClassResponse",

    # ── NEW: Foundational Skill Entries ─────────────────────────
    "SkillRating",
    "FoundationalSkillEntryCreate",
    "FoundationalSkillEntryUpdate",
    "FoundationalSkillEntryResponse",
    "FoundationalSkillBulkEntry",
    "FoundationalSkillBulkCreate",
    "SkillDomainGroup",
    "StudentSkillReport",

    # ── NEW: Assessment Plan Assignments ────────────────────────
    "AssessmentPlanAssignmentCreate",
    "AssessmentPlanAssignmentResponse",

    # ── NEW: Engine — Component-Based Marks (Input) ─────────────
    "ComponentMarkEntry",
    "SubjectMarkEntry",
    "BulkComponentMarksCreate",

    # ── NEW: Engine — Component-Based Marks (Output) ────────────
    "ComponentMarkResponse",
    "SubjectMarkResponse",
    "StudentMarksheetResponse",
    "ClassMarksheetResponse",

    # ── NEW: Engine — Report Card Responses ─────────────────────
    "CoScholasticEntry",
    "AttendanceSummary",
    "ReportCardRemarks",
    "ReportCardResponse",
    "AnnualReportResponse",

    # ── NEW: Engine — Assessment Presets ────────────────────────
    "ExamTypePresetItem",
    "AssessmentPresetResponse",
    "ApplyPresetRequest",
    "ApplyPresetResponse",

    # ── NEW: Engine — Teacher Authorization ─────────────────────
    "TeacherSubjectAccessResponse",
    "TeacherMarksEntryScope",

    # ── NEW: Engine — Pre-Primary Report Card ──────────────────
    "SkillAssessmentItem",
    "SkillDomainReportEntry",
    "PrePrimaryReportCardResponse",
]