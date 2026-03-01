"""
HR / Staff Management Module — Public Surface

This is the public API of the HR module. Other modules (timetable, AI agent,
etc.) should import HR models from here — never reach into internal files.

Usage::

    from app.modules.hr import Teacher, StaffAttendance, StaffLeave
"""

from app.modules.hr.models.attendance import (
    StaffAttendance,
    StaffLateArrival,
    StaffShift,
    StaffShiftAssignment,
)
from app.modules.hr.models.biometric import BiometricDevice, BiometricLog
from app.modules.hr.models.collaboration import (
    StaffInventoryAssignment,
    StaffTask,
    StaffWallComment,
    StaffWallLike,
    StaffWallPost,
)
from app.modules.hr.models.development import (
    StaffFeedback,
    StaffFeedbackCycle,
    StaffProfessionalDevelopment,
)
from app.modules.hr.models.leaves import StaffLeave
from app.modules.hr.models.teacher import EmploymentStatus, Teacher, TeacherSubject

__all__ = [
    "Teacher",
    "TeacherSubject",
    "EmploymentStatus",
    "StaffAttendance",
    "StaffShift",
    "StaffShiftAssignment",
    "StaffLateArrival",
    "BiometricDevice",
    "BiometricLog",
    "StaffLeave",
    "StaffProfessionalDevelopment",
    "StaffFeedbackCycle",
    "StaffFeedback",
    "StaffWallPost",
    "StaffWallComment",
    "StaffWallLike",
    "StaffTask",
    "StaffInventoryAssignment",
]
