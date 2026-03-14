"""
HR Module Schemas — Public API Surface

Re-exports every Pydantic schema so consumers can write:
    from app.modules.hr.schemas import TeacherCreate, TeacherResponse
"""

from __future__ import annotations

# ── teacher.py ────────────────────────────────────────────────────────
from app.modules.hr.schemas.teacher import (
    EmploymentStatusCreate,
    EmploymentStatusResponse,
    EmploymentStatusUpdate,
    TeacherCreate,
    TeacherListResponse,
    TeacherResponse,
    TeacherSubjectCreate,
    TeacherSubjectResponse,
    TeacherSubjectUpdate,
    TeacherSummary,
    TeacherUpdate,
    # New schemas
    TeacherSubjectBriefResponse,
    TeacherWithSubjectsResponse,
    TeacherTimetableSlot,
    TeacherTimetableResponse,
    TeacherClassResponse,
)

# ── attendance.py ─────────────────────────────────────────────────────
from app.modules.hr.schemas.attendance import (
    CheckInRequest,
    CheckOutRequest,
    DailySummaryResponse,
    ExcuseLateRequest,
    ManualAttendanceRequest,
    MonthlyStatsResponse,
    ShiftAssignmentResponse,
    ShiftAssignRequest,
    StaffAttendanceResponse,
    StaffLateArrivalResponse,
    StaffShiftCreate,
    StaffShiftResponse,
    StaffShiftUpdate,
)

# ── biometric.py ──────────────────────────────────────────────────────
from app.modules.hr.schemas.biometric import (
    BiometricDeviceCreate,
    BiometricDeviceResponse,
    BiometricDeviceUpdate,
    BiometricLogEntry,
    BiometricLogIngestRequest,
    BiometricLogResponse,
    BiometricProcessResult,
    BiometricProcessTriggerRequest,
)

# ── leaves.py ─────────────────────────────────────────────────────────
from app.modules.hr.schemas.leaves import (
    LeaveApplyRequest,
    LeaveDecisionRequest,
    LeaveListResponse,
    StaffLeaveResponse,
    StaffLeaveSummary,
)

# ── development.py ────────────────────────────────────────────────────
from app.modules.hr.schemas.development import (
    FeedbackCycleCreate,
    FeedbackCycleResponse,
    FeedbackCycleUpdate,
    FeedbackSubmitRequest,
    ProfessionalDevelopmentCreate,
    ProfessionalDevelopmentResponse,
    ProfessionalDevelopmentUpdate,
    StaffFeedbackResponse,
)

# ── collaboration.py ──────────────────────────────────────────────────
from app.modules.hr.schemas.collaboration import (
    InventoryAssignRequest,
    InventoryReturnRequest,
    LikeToggleResponse,
    StaffInventoryAssignmentResponse,
    StaffTaskCreate,
    StaffTaskResponse,
    StaffTaskSummary,
    StaffTaskUpdate,
    StaffWallCommentCreate,
    StaffWallCommentResponse,
    StaffWallPostCreate,
    StaffWallPostResponse,
    StaffWallPostSummary,
    StaffWallPostUpdate,
    TaskListResponse,
    TaskStatusUpdateRequest,
)

__all__ = [
    # teacher
    "EmploymentStatusCreate",
    "EmploymentStatusUpdate",
    "EmploymentStatusResponse",
    "TeacherCreate",
    "TeacherUpdate",
    "TeacherSummary",
    "TeacherResponse",
    "TeacherSubjectCreate",
    "TeacherSubjectUpdate",
    "TeacherSubjectResponse",
    "TeacherListResponse",
    # attendance
    "StaffShiftCreate",
    "StaffShiftUpdate",
    "StaffShiftResponse",
    "ShiftAssignRequest",
    "ShiftAssignmentResponse",
    "CheckInRequest",
    "CheckOutRequest",
    "ManualAttendanceRequest",
    "StaffAttendanceResponse",
    "DailySummaryResponse",
    "MonthlyStatsResponse",
    "StaffLateArrivalResponse",
    "ExcuseLateRequest",
    # biometric
    "BiometricDeviceCreate",
    "BiometricDeviceUpdate",
    "BiometricDeviceResponse",
    "BiometricLogEntry",
    "BiometricLogIngestRequest",
    "BiometricLogResponse",
    "BiometricProcessTriggerRequest",
    "BiometricProcessResult",
    # leaves
    "LeaveApplyRequest",
    "LeaveDecisionRequest",
    "StaffLeaveResponse",
    "StaffLeaveSummary",
    "LeaveListResponse",
    # development
    "ProfessionalDevelopmentCreate",
    "ProfessionalDevelopmentUpdate",
    "ProfessionalDevelopmentResponse",
    "FeedbackCycleCreate",
    "FeedbackCycleUpdate",
    "FeedbackCycleResponse",
    "FeedbackSubmitRequest",
    "StaffFeedbackResponse",
    # collaboration
    "StaffWallPostCreate",
    "StaffWallPostUpdate",
    "StaffWallPostSummary",
    "StaffWallPostResponse",
    "StaffWallCommentCreate",
    "StaffWallCommentResponse",
    "LikeToggleResponse",
    "StaffTaskCreate",
    "StaffTaskUpdate",
    "TaskStatusUpdateRequest",
    "StaffTaskSummary",
    "StaffTaskResponse",
    "TaskListResponse",
    "InventoryAssignRequest",
    "InventoryReturnRequest",
    "StaffInventoryAssignmentResponse",
    # teacher (new)
    "TeacherSubjectBriefResponse",
    "TeacherWithSubjectsResponse",
    "TeacherTimetableSlot",
    "TeacherTimetableResponse",
    "TeacherClassResponse",
]
