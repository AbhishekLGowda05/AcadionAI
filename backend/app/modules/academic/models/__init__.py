"""
Academic Module — SQLAlchemy ORM Models

Public re-exports for all academic domain models.  Other modules and layers
(repositories, services, API) should import from here::

    from app.modules.academic.models import Class, Subject, Stream

Model inventory:

**Academic Structure**
    - ``Stream``          — Academic streams (Science, Commerce, Arts, etc.)
    - ``Subject``         — School-wide subject definitions
    - ``StreamSubject``   — Stream ↔ Subject many-to-many with compulsory flag
    - ``Class``           — Grade-level + section within an academic year
    - ``ClassSubject``    — Class ↔ Subject mapping with optional teacher
    - ``ClassPeriod``     — Period/slot definitions for a school's timetable

**Curriculum & Teaching**
    - ``CurriculumStructure``   — Curriculum definitions per subject/class
    - ``TeachingPlanTemplate``  — Reusable teaching plan templates
    - ``TeachingPlan``          — Active teaching plans
    - ``SyllabusCoverage``      — Syllabus progress tracking

**Exams & Grading**
    - ``ExamType``              — Exam type definitions (midterm, final, etc.)
    - ``Exam``                  — Scheduled examination events
    - ``ExamClassMapping``      — Exam ↔ Class link
    - ``Mark``                  — Student scores per exam + subject + component
    - ``GradingScale``          — Grading scale definitions
    - ``GradeDefinition``       — Grade letter/point definitions
    - ``SubjectExamComponent``  — Subject component breakdown (Theory, Practical, etc.)
    - ``ClassAssessmentConfig`` — Grade-group assessment mode + display config
    - ``ExamSubjectScope``      — Subjects expected per class per exam
    - ``FoundationalSkillEntry``— Pre-primary skill-based assessment entries
    - ``AssessmentPlanAssignment`` — Assessment plan preset applied per school/year

**Objective Exams**
    - ``QuestionBank``              — School-scoped question repository
    - ``ObjectiveExam``             — Objective/MCQ exam definitions
    - ``ObjectiveExamQuestion``     — Exam ↔ Question link
    - ``StudentObjectiveAnswer``    — Student answers (partitioned)
    - ``ObjectiveExamResult``       — Aggregated results per student per exam

**Assessments & Reports**
    - ``BaselineAssessment``        — Baseline assessment definitions
    - ``BaselineAssessmentScore``   — Baseline assessment scores
    - ``CoScholasticArea``          — Co-scholastic area definitions
    - ``CoScholasticGrade``         — Co-scholastic grades per student
    - ``ReportCardTemplate``        — Report card template definitions
    - ``StudentReportCard``         — Generated student report cards

RULE: This __init__.py must NEVER import database sessions, engines, or
config objects.  Those trigger engine creation at import time and corrupt
the test environment.

Safe to import here: models, schemas, service classes, enums
NOT safe to import here: get_db, create_engine, settings, session
"""

from app.modules.academic.models.stream import Stream
from app.modules.academic.models.subjects import Subject
from app.modules.academic.models.stream_subjects import StreamSubject
from app.modules.academic.models.classes import Class
from app.modules.academic.models.class_subjects import ClassSubject
from app.modules.academic.models.class_periods import ClassPeriod
from app.modules.academic.models.curriculum_structure import CurriculumStructure
from app.modules.academic.models.teaching_plan_templates import TeachingPlanTemplate
from app.modules.academic.models.teaching_plans import TeachingPlan
from app.modules.academic.models.syllabus_coverage import SyllabusCoverage
from app.modules.academic.models.exam_types import ASSESSMENT_CATEGORY_DB, ExamType
from app.modules.academic.models.exams import Exam
from app.modules.academic.models.exam_class_mapping import ExamClassMapping
from app.modules.academic.models.subject_exam_components import (
    AGGREGATION_STRATEGY_DB,
    COMPONENT_TYPE_DB,
    SubjectExamComponent,
)
from app.modules.academic.models.class_assessment_config import (
    ClassAssessmentConfig,
    GRADING_MODE_DB,
)
from app.modules.academic.models.foundational_skill_entries import FoundationalSkillEntry
from app.modules.academic.models.assessment_plan_assignments import AssessmentPlanAssignment
from app.modules.academic.models.exam_subject_scope import ExamSubjectScope
from app.modules.academic.models.marks import Mark
from app.modules.academic.models.grading_scales import GradingScale
from app.modules.academic.models.grade_definitions import GradeDefinition
from app.modules.academic.models.objective_exams import (
    QuestionBank,
    ObjectiveExam,
    ObjectiveExamQuestion,
    StudentObjectiveAnswer,
    ObjectiveExamResult,
)
from app.modules.academic.models.assessments_reports import (
    BaselineAssessment,
    BaselineAssessmentScore,
    CoScholasticArea,
    CoScholasticGrade,
    ReportCardTemplate,
    StudentReportCard,
)


__all__ = [
    "AGGREGATION_STRATEGY_DB",
    "ASSESSMENT_CATEGORY_DB",
    "COMPONENT_TYPE_DB",
    "GRADING_MODE_DB",
    "Stream",
    "Subject",
    "StreamSubject",
    "Class",
    "ClassSubject",
    "ClassPeriod",
    "CurriculumStructure",
    "TeachingPlanTemplate",
    "TeachingPlan",
    "SyllabusCoverage",
    "ExamType",
    "Exam",
    "ExamClassMapping",
    "SubjectExamComponent",
    "ClassAssessmentConfig",
    "FoundationalSkillEntry",
    "AssessmentPlanAssignment",
    "ExamSubjectScope",
    "Mark",
    "GradingScale",
    "GradeDefinition",
    "QuestionBank",
    "ObjectiveExam",
    "ObjectiveExamQuestion",
    "StudentObjectiveAnswer",
    "ObjectiveExamResult",
    "BaselineAssessment",
    "BaselineAssessmentScore",
    "CoScholasticArea",
    "CoScholasticGrade",
    "ReportCardTemplate",
    "StudentReportCard",
]