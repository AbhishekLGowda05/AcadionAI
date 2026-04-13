"""
Academic Domain Services — Package Init

Re-exports for all domain services added in the assessment engine phase.
Entity services remain in the original ``services.py``.
"""

from app.modules.academic.domain_services.assessment_plan_service import (
    AssessmentPlanService,
)
from app.modules.academic.domain_services.class_assessment_config_service import (
    ClassAssessmentConfigService,
)
from app.modules.academic.domain_services.subject_exam_component_service import (
    SubjectExamComponentService,
)
from app.modules.academic.domain_services.exam_subject_scope_service import (
    ExamSubjectScopeService,
)
from app.modules.academic.domain_services.foundational_skill_entry_service import (
    FoundationalSkillEntryService,
)
from app.modules.academic.domain_services.mark_aggregation_service import (
    MarkAggregationService,
)
from app.modules.academic.domain_services.report_card_renderer_service import (
    ReportCardRendererService,
)

__all__ = [
    "AssessmentPlanService",
    "ClassAssessmentConfigService",
    "SubjectExamComponentService",
    "ExamSubjectScopeService",
    "FoundationalSkillEntryService",
    "MarkAggregationService",
    "ReportCardRendererService",
]
