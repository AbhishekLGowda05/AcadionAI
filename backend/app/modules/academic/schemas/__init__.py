"""
Academic Module — Pydantic Schemas (API Contracts)

Re-exports for all academic request/response schemas.
"""

from app.modules.academic.schemas.streams import (
    StreamCreate,
    StreamUpdate,
    StreamResponse,
)
from app.modules.academic.schemas.subjects import (
    SubjectCreate,
    SubjectUpdate,
    SubjectResponse,
)
from app.modules.academic.schemas.stream_subjects import (
    StreamSubjectCreate,
    StreamSubjectResponse,
)
from app.modules.academic.schemas.classes import (
    ClassCreate,
    ClassUpdate,
    ClassResponse,
)
from app.modules.academic.schemas.class_subjects import (
    ClassSubjectCreate,
    ClassSubjectUpdate,
    ClassSubjectResponse,
)
from app.modules.academic.schemas.class_periods import (
    ClassPeriodCreate,
    ClassPeriodUpdate,
    ClassPeriodResponse,
)

__all__ = [
    # Stream
    "StreamCreate",
    "StreamUpdate",
    "StreamResponse",
    # Subject
    "SubjectCreate",
    "SubjectUpdate",
    "SubjectResponse",
    # StreamSubject
    "StreamSubjectCreate",
    "StreamSubjectResponse",
    # Class
    "ClassCreate",
    "ClassUpdate",
    "ClassResponse",
    # ClassSubject
    "ClassSubjectCreate",
    "ClassSubjectUpdate",
    "ClassSubjectResponse",
    # ClassPeriod
    "ClassPeriodCreate",
    "ClassPeriodUpdate",
    "ClassPeriodResponse",
]