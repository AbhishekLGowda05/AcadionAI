"""
HR Models — Re-export Surface

Convenience package that re-exports every model defined across the
six HR model files so callers can do::

    from app.modules.hr.models import Teacher, StaffAttendance, StaffLeave, ...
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
    # teacher.py
    "EmploymentStatus",
    "Teacher",
    "TeacherSubject",
    # attendance.py
    "StaffShift",
    "StaffShiftAssignment",
    "StaffAttendance",
    "StaffLateArrival",
    # biometric.py
    "BiometricDevice",
    "BiometricLog",
    # leaves.py
    "StaffLeave",
    # development.py
    "StaffProfessionalDevelopment",
    "StaffFeedbackCycle",
    "StaffFeedback",
    # collaboration.py
    "StaffWallPost",
    "StaffWallComment",
    "StaffWallLike",
    "StaffTask",
    "StaffInventoryAssignment",
]
