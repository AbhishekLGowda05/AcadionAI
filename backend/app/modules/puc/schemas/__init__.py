from app.modules.puc.schemas.calendar import (
    BulkCancelRequest,
    BulkCancelResponse,
    CalendarEventCreate,
    CalendarEventResponse,
    CalendarEventUpdate,
    PucCalendarEventType,
)
from app.modules.puc.schemas.constants import (
    AttemptNumber,
    PucAttendanceStatus,
    PucExaminerType,
    PucOfferingType,
    PucPartType,
    PucSessionType,
    PucSubjectRole,
    PucYear,
    quantize_marks_decimal,
)
from app.modules.puc.schemas.assessment import (
    EligibilityOverrideRequest,
    IaConfigCreate,
    IaConfigListCreate,
    IaConfigResponse,
    IaConfigUpdate,
    InternalAssessmentCreate,
    InternalAssessmentResponse,
    InternalAssessmentUpdate,
)
from app.modules.puc.schemas.attendance import (
    AttendanceSummary,
    BulkAttendanceCreate,
    InstructionalSessionCreate,
    InstructionalSessionResponse,
    InstructionalSessionUpdate,
    SubjectAttendanceCreate,
    SubjectAttendanceResponse,
    SubjectAttendanceUpdate,
)
from app.modules.puc.schemas.combination import (
    CombinationCreate,
    CombinationResponse,
    CombinationSubjectCreate,
    CombinationSubjectResponse,
    CombinationSubjectUpdate,
    CombinationUpdate,
)
from app.modules.puc.schemas.enrollment import (
    OfferingStudentCreate,
    OfferingStudentResponse,
    OfferingStudentSummary,
    StudentSubjectCreate,
    StudentSubjectResponse,
    StudentSubjectUpdate,
    SubjectOfferingCreate,
    SubjectOfferingResponse,
    SubjectOfferingUpdate,
)
from app.modules.puc.schemas.exam import (
    BoardExamAttemptCreate,
    BoardExamAttemptResponse,
    BoardExamAttemptUpdate,
    PracticalRecordCreate,
    PracticalRecordResponse,
    PracticalRecordUpdate,
)
from app.modules.puc.schemas.report import (
    EligibilitySnapshotCreate,
    EligibilitySnapshotResponse,
    StudentEligibilityReport,
    StudentIaMarksSummary,
    SubjectAttendanceSummary,
)
from app.modules.puc.schemas.schedule import (
    ScheduleCreate,
    ScheduleResponse,
    ScheduleUpdate,
)

__all__ = [
    # calendar
    "PucCalendarEventType",
    "CalendarEventCreate",
    "CalendarEventUpdate",
    "CalendarEventResponse",
    "BulkCancelRequest",
    "BulkCancelResponse",
    # combination
    "PucPartType",
    "PucSubjectRole",
    "CombinationSubjectCreate",
    "CombinationSubjectUpdate",
    "CombinationSubjectResponse",
    "CombinationCreate",
    "CombinationUpdate",
    "CombinationResponse",
    # enrollment
    "PucOfferingType",
    "StudentSubjectCreate",
    "StudentSubjectUpdate",
    "StudentSubjectResponse",
    "SubjectOfferingCreate",
    "SubjectOfferingUpdate",
    "OfferingStudentSummary",
    "SubjectOfferingResponse",
    "OfferingStudentCreate",
    "OfferingStudentResponse",
    # attendance
    "PucAttendanceStatus",
    "PucSessionType",
    "InstructionalSessionCreate",
    "InstructionalSessionUpdate",
    "AttendanceSummary",
    "InstructionalSessionResponse",
    "SubjectAttendanceCreate",
    "SubjectAttendanceUpdate",
    "SubjectAttendanceResponse",
    "BulkAttendanceCreate",
    # assessment + eligibility override
    "EligibilityOverrideRequest",
    "IaConfigCreate",
    "IaConfigUpdate",
    "IaConfigResponse",
    "IaConfigListCreate",
    "InternalAssessmentCreate",
    "InternalAssessmentUpdate",
    "InternalAssessmentResponse",
    # exam
    "PucExaminerType",
    "PucYear",
    "AttemptNumber",
    "BoardExamAttemptCreate",
    "BoardExamAttemptUpdate",
    "BoardExamAttemptResponse",
    "PracticalRecordCreate",
    "PracticalRecordUpdate",
    "PracticalRecordResponse",
    # schedule
    "ScheduleCreate",
    "ScheduleUpdate",
    "ScheduleResponse",
    # report
    "EligibilitySnapshotCreate",
    "EligibilitySnapshotResponse",
    "SubjectAttendanceSummary",
    "StudentIaMarksSummary",
    "StudentEligibilityReport",
    "quantize_marks_decimal",
]
