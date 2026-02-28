"""
HR Module Services — Public API Surface

Re-exports every service class so consumers can write:
    from app.modules.hr.services import TeacherService, AttendanceService
"""

from __future__ import annotations

from app.modules.hr.services.attendance_service import AttendanceService
from app.modules.hr.services.biometric_service import BiometricService
from app.modules.hr.services.collaboration_service import CollaborationService
from app.modules.hr.services.leave_service import LeaveAndDevelopmentService
from app.modules.hr.services.teacher_service import TeacherService

__all__ = [
    "AttendanceService",
    "BiometricService",
    "CollaborationService",
    "LeaveAndDevelopmentService",
    "TeacherService",
]
