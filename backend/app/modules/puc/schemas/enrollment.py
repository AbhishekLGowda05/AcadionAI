from __future__ import annotations

import datetime as dt

from pydantic import BaseModel, ConfigDict, Field

from app.modules.puc.schemas.constants import PucOfferingType, PucSubjectRole


# ---------------------------------------------------------------------------
# PucStudentSubject
# ---------------------------------------------------------------------------

class StudentSubjectCreate(BaseModel):
    student_id: int
    academic_year_id: int
    combination_id: int
    subject_id: int
    subject_role: PucSubjectRole


class StudentSubjectUpdate(BaseModel):
    is_active: bool | None = None
    withdrawn_at: dt.datetime | None = None


class StudentSubjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    student_id: int
    academic_year_id: int
    combination_id: int
    subject_id: int
    subject_role: str
    is_active: bool
    enrolled_at: dt.datetime
    withdrawn_at: dt.datetime | None


# ---------------------------------------------------------------------------
# PucSubjectOffering
# ---------------------------------------------------------------------------

class SubjectOfferingCreate(BaseModel):
    academic_year_id: int
    subject_id: int
    teacher_id: int
    offering_type: PucOfferingType = "theory"
    group_name: str | None = Field(default=None, max_length=100)
    group_code: str | None = Field(default=None, max_length=50)
    room_number: str | None = Field(default=None, max_length=50)
    max_students: int | None = Field(default=None, ge=1)


class SubjectOfferingUpdate(BaseModel):
    teacher_id: int | None = None
    offering_type: PucOfferingType | None = None
    group_name: str | None = Field(default=None, max_length=100)
    group_code: str | None = Field(default=None, max_length=50)
    room_number: str | None = Field(default=None, max_length=50)
    max_students: int | None = Field(default=None, ge=1)
    is_active: bool | None = None


class OfferingStudentSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    student_id: int
    is_active: bool
    enrolled_at: dt.datetime


class SubjectOfferingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int
    subject_id: int
    teacher_id: int
    offering_type: str
    group_name: str | None
    group_code: str | None
    room_number: str | None
    max_students: int | None
    is_active: bool
    created_at: dt.datetime
    updated_at: dt.datetime
    enrolled_students: list[OfferingStudentSummary] = []


# ---------------------------------------------------------------------------
# PucOfferingStudent
# ---------------------------------------------------------------------------

class OfferingStudentCreate(BaseModel):
    offering_id: int
    student_id: int
    subject_id: int
    academic_year_id: int


class OfferingStudentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    offering_id: int
    student_id: int
    school_id: int
    subject_id: int
    academic_year_id: int
    is_active: bool
    enrolled_at: dt.datetime


__all__ = [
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
]
