"""
Central Model Registry

Ensures ALL SQLAlchemy models are imported and registered with Base.
This must be imported at application startup.
"""

# Core
from app.modules.core.models.school import School

# Academic
from app.modules.academic.models.stream import Stream
from app.modules.academic.models.teacher_stub import Teacher


__all__ = [
    "School",
    "Stream",
    "Teacher"
]
