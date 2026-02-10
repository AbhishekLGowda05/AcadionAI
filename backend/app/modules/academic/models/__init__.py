"""
Academic Module — SQLAlchemy ORM Models

Public re-exports for all academic domain models.  Other modules and layers
(repositories, services, API) should import from here::

    from app.modules.academic.models import Class, Subject, Stream

Model inventory (6 models across 6 files):

**Academic Structure**
    - ``Stream``          — Academic streams (Science, Commerce, Arts, etc.)
    - ``Subject``         — School-wide subject definitions
    - ``StreamSubject``   — Stream ↔ Subject many-to-many with compulsory flag
    - ``Class``           — Grade-level + section within an academic year
    - ``ClassSubject``    — Class ↔ Subject mapping with optional teacher
    - ``ClassPeriod``     — Period/slot definitions for a school's timetable
"""

from app.modules.academic.models.stream import Stream
from app.modules.academic.models.subjects import Subject
from app.modules.academic.models.stream_subjects import StreamSubject
from app.modules.academic.models.classes import Class
from app.modules.academic.models.class_subjects import ClassSubject
from app.modules.academic.models.class_periods import ClassPeriod

__all__ = [
    "Stream",
    "Subject",
    "StreamSubject",
    "Class",
    "ClassSubject",
    "ClassPeriod",
]