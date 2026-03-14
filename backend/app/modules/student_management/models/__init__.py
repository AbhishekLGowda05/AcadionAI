"""
Student Management Module — ORM Models
=======================================

Tables owned by this module:
  - students             → Student
  - student_contacts     → StudentContact
  - student_documents    → StudentDocument
  - class_history        → ClassHistory
  - student_measurements → StudentMeasurement

NOT modelled here:
  - student_progress_secure  → This is a PostgreSQL VIEW, not a base table.
                               Access via raw SQL in a future ViewRepository.
                               Never create an ORM class for a database view.

Cross-module FK targets (referenced but NOT owned):
  - classes.class_id         → Owned by Module 3: Academics
  - academic_years.id        → Owned by Module 3: Academics
  - teachers.teacher_id      → Owned by Module 3: Academics
  - schools.school_id        → Owned by Module 1: Core
  - profiles.user_id         → Owned by Module 1: Core (maps to auth.users.id)
"""

from app.modules.student_management.models.student import Student
from app.modules.student_management.models.student_contact import StudentContact
from app.modules.student_management.models.student_document import StudentDocument
from app.modules.student_management.models.class_history import ClassHistory
from app.modules.student_management.models.student_measurement import StudentMeasurement
from app.modules.student_management.models.student_achievement import StudentAchievement

__all__ = [
    "Student",
    "StudentContact",
    "StudentDocument",
    "ClassHistory",
    "StudentMeasurement",
    "StudentAchievement",
]
