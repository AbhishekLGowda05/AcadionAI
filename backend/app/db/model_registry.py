"""
Central Model Registry

Ensures ALL SQLAlchemy models are imported and registered with Base.
This must be imported at application startup.
"""

# Core
from app.modules.core.models.school import School

# Academic
from app.modules.academic.models.stream import Stream

# HR — real Teacher model (owns the "teachers" table)
from app.modules.hr.models.teacher import Teacher


__all__ = [
    "School",
    "Stream",
    "Teacher",
]
