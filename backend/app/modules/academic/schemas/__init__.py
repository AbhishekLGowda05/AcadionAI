"""
Academic Module — Pydantic Schemas (API Contracts)

Re-exports for all academic request/response schemas.
"""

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

# ── Phase 2 ────────────────────────────────────────────────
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
)
from app.modules.academic.schemas.exam_types import (
    ExamTypeCreate,
    ExamTypeUpdate,
    ExamTypeResponse,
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
)
from app.modules.academic.schemas.grade_definitions import (
    GradeDefinitionCreate,
    GradeDefinitionUpdate,
    GradeDefinitionResponse,
)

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
)
from app.modules.academic.schemas.co_scholastic_areas import (
    CoScholasticAreaCreate,
    CoScholasticAreaUpdate,
    CoScholasticAreaResponse,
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
)
from app.modules.academic.schemas.student_report_cards import (
    StudentReportCardCreate,
    StudentReportCardUpdate,
    StudentReportCardResponse,
    PublishBatchRequest,
)


__all__ = [
    # Stream
    "StreamCreate",
    "StreamUpdate",
    "StreamResponse",
    # Subject
    "SubjectCreate",
    "SubjectUpdate",
    "SubjectResponse",
    "SubjectBulkCreate",
    "SubjectClassResponse",
    # StreamSubject
    "StreamSubjectCreate",
    "StreamSubjectResponse",
    # Class
    "ClassCreate",
    "ClassUpdate",
    "ClassResponse",
    "ClassStudentResponse",
    "ClassSummaryResponse",
    "ClassBulkCreate",
    "AssignClassTeacherRequest",
    # ClassSubject
    "ClassSubjectCreate",
    "ClassSubjectUpdate",
    "ClassSubjectResponse",
    # ClassPeriod
    "ClassPeriodCreate",
    "ClassPeriodUpdate",
    "ClassPeriodResponse",
    # CurriculumStructure
    "CurriculumStructureCreate",
    "CurriculumStructureUpdate",
    "CurriculumStructureResponse",
    # TeachingPlanTemplate
    "TeachingPlanTemplateCreate",
    "TeachingPlanTemplateUpdate",
    "TeachingPlanTemplateResponse",
    #  TeachingPlan
    "TeachingPlanCreate",
    "TeachingPlanUpdate",
    "TeachingPlanResponse",
    #  SyllabusCoverage
    "SyllabusCoverageCreate",
    "SyllabusCoverageUpdate",
    "SyllabusCoverageResponse",
    #  ExamType
    "ExamTypeCreate",
    "ExamTypeUpdate",
    "ExamTypeResponse",
    #  Exam
    "ExamCreate",
    "ExamUpdate",
    "ExamResponse",
    "ExamKPIResponse",
    "MarksStatusResponse",
    "RanklistEntryResponse",
    #  ExamClassMapping
    "ExamClassMappingCreate",
    "ExamClassMappingResponse",
    # Mark
    "MarkCreate",
    "MarkUpdate",
    "MarkResponse",
    "MarkBulkEntry",
    "SubjectStatisticsResponse",
    "MarksKPIResponse",
    "ClassPerformanceBarItem",
    "ClassPerformanceBarResponse",
    "StudentProgressionItem",
    "StudentProgressionResponse",
    "SubjectTrendItem",
    "SubjectTrendResponse",
    "StudentExamMarksResponse",
    #  GradingScale
    "GradingScaleCreate",
    "GradingScaleUpdate",
    "GradingScaleResponse",
    # GradeDefinition
    "GradeDefinitionCreate",
    "GradeDefinitionUpdate",
    "GradeDefinitionResponse",
    #  QuestionBank
    "QuestionBankCreate",
    "QuestionBankUpdate",
    "QuestionBankResponse",
    "QuestionBankBulkCreate",
    #  ObjectiveExam
    "ObjectiveExamCreate",
    "ObjectiveExamUpdate",
    "ObjectiveExamResponse",
    #  ObjectiveExamQuestion
    "ObjectiveExamQuestionCreate",
    "ObjectiveExamQuestionResponse",
    "ObjectiveExamQuestionBulkCreate",
    #  StudentObjectiveAnswer
    "StudentObjectiveAnswerCreate",
    "StudentObjectiveAnswerResponse",
    "StudentObjectiveAnswerSingle",
    "StudentObjectiveAnswerBulkCreate",
    "CorrectnessSummaryResponse",
    # ObjectiveExamResult
    "ObjectiveExamResultCreate",
    "ObjectiveExamResultResponse",
    #phase 5
    "BaselineAssessmentCreate",
    "BaselineAssessmentUpdate",
    "BaselineAssessmentResponse",
    "BaselineAssessmentScoreCreate",
    "BaselineAssessmentScoreUpdate",
    "BaselineAssessmentScoreResponse",
    "BaselineScoreBulkEntry",
    "BaselineScoreBulkCreate",
    "ProficiencyDistributionResponse",
    "CoScholasticAreaCreate",
    "CoScholasticAreaUpdate",
    "CoScholasticAreaResponse",
    "CoScholasticGradeCreate",
    "CoScholasticGradeUpdate",
    "CoScholasticGradeResponse",
    "CoScholasticGradeBulkEntry",
    "CoScholasticGradeBulkCreate",
    "ReportCardTemplateCreate",
    "ReportCardTemplateUpdate",
    "ReportCardTemplateResponse",
    "StudentReportCardCreate",
    "StudentReportCardUpdate",
    "StudentReportCardResponse",
    "PublishBatchRequest",
]