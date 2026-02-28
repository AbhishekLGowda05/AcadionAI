"""
Academic Module — SQLAlchemy ORM Models

Public re-exports for all academic domain models.  Other modules and layers
(repositories, services, API) should import from here::

    from app.modules.academic.models import Class, Subject, Stream

Model inventory (6 models across 6 files):

**Academic Structure**
    - ``Stream``          — Academic streams (Science, Commerce, Arts, etc.)
    - ``Subject``         — School-wide subject definitions
    - ``StreamSubject``   — Stream ↔ Subject many-to-many with compulsory flag
    - ``Class``           — Grade-level + section within an academic year
    - ``ClassSubject``    — Class ↔ Subject mapping with optional teacher
    - ``ClassPeriod``     — Period/slot definitions for a school's timetable

**Curriculum & Teaching (Phase 2)**
    - ``CurriculumStructure``   — Curriculum definitions per subject/class
    - ``TeachingPlanTemplate``  — Reusable teaching plan templates
    - ``TeachingPlan``          — Active teaching plans
    - ``SyllabusCoverage``      — Syllabus progress tracking

**Exams & Grading (Phase 3)**
    - ``ExamType``          — Exam type definitions (midterm, final, etc.)
    - ``Exam``              — Scheduled examination events
    - ``ExamClassMapping``  — Exam ↔ Class link
    - ``Mark``              — Student scores per exam + subject
    - ``GradingScale``      — Grading scale definitions
    - ``GradeDefinition``   — Grade letter/point definitions

**Objective Exams (Phase 4)**
    - ``QuestionBank``              — School-scoped question repository
    - ``ObjectiveExam``             — Objective/MCQ exam definitions
    - ``ObjectiveExamQuestion``     — Exam ↔ Question link
    - ``StudentObjectiveAnswer``    — Student answers (partitioned)
    - ``ObjectiveExamResult``       — Aggregated results per student per exam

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
from app.modules.academic.models.teacher_stub import Teacher
from app.modules.academic.models.class_subjects import ClassSubject
from app.modules.academic.models.class_periods import ClassPeriod
from app.modules.academic.models.curriculum_structure import CurriculumStructure
from app.modules.academic.models.teaching_plan_templates import TeachingPlanTemplate
from app.modules.academic.models.teaching_plans import TeachingPlan
from app.modules.academic.models.syllabus_coverage import SyllabusCoverage
from app.modules.academic.models.exam_types import ExamType
from app.modules.academic.models.exams import Exam
from app.modules.academic.models.exam_class_mapping import ExamClassMapping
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
    "Stream",
    "Subject",
    "StreamSubject",
    "Class",
    "Teacher",
    "ClassSubject",
    "ClassPeriod",
    "CurriculumStructure",
    "TeachingPlanTemplate",
    "TeachingPlan",
    "SyllabusCoverage",
    "ExamType",
    "Exam",
    "ExamClassMapping",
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