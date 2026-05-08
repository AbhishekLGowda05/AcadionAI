from app.modules.puc.repositories.assessment_repository import PucAssessmentRepository
from app.modules.puc.repositories.calendar_repository import PucCalendarRepository
from app.modules.puc.repositories.attendance_repository import PucAttendanceRepository
from app.modules.puc.repositories.combination_repository import PucCombinationRepository
from app.modules.puc.repositories.combination_subject_repository import PucCombinationSubjectRepository
from app.modules.puc.repositories.eligibility_repository import PucEligibilityRepository
from app.modules.puc.repositories.exam_repository import PucExamRepository
from app.modules.puc.repositories.ia_config_repository import PucIaConfigRepository
from app.modules.puc.repositories.offering_repository import PucOfferingRepository
from app.modules.puc.repositories.offering_student_repository import PucOfferingStudentRepository
from app.modules.puc.repositories.practical_repository import PucPracticalRepository
from app.modules.puc.repositories.puc_scoped_repository import PucScopedRepository
from app.modules.puc.repositories.schedule_repository import PucScheduleRepository
from app.modules.puc.repositories.session_repository import PucSessionRepository
from app.modules.puc.repositories.student_subject_repository import PucStudentSubjectRepository

__all__ = [
    "PucAssessmentRepository",
    "PucCalendarRepository",
    "PucAttendanceRepository",
    "PucCombinationRepository",
    "PucCombinationSubjectRepository",
    "PucEligibilityRepository",
    "PucExamRepository",
    "PucIaConfigRepository",
    "PucOfferingRepository",
    "PucOfferingStudentRepository",
    "PucPracticalRepository",
    "PucScheduleRepository",
    "PucScopedRepository",
    "PucSessionRepository",
    "PucStudentSubjectRepository",
]
