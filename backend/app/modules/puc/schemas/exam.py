from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.puc.schemas.constants import (
    AttemptNumber,
    PucExaminerType,
    PucYear,
    quantize_marks_decimal,
)


# ---------------------------------------------------------------------------
# PucBoardExamAttempt
# ---------------------------------------------------------------------------

class BoardExamAttemptCreate(BaseModel):
    student_id: int
    academic_year_id: int
    subject_id: int
    puc_year: PucYear
    attempt_number: AttemptNumber
    theory_marks: Decimal | None = None
    theory_max: Decimal = Field(default=Decimal("70"), gt=0)
    practical_marks: Decimal | None = None
    practical_max: Decimal | None = Field(default=None, gt=0)
    ia_marks: Decimal | None = None
    ia_max: Decimal = Field(default=Decimal("20"), gt=0)
    is_pass: bool | None = None
    result_date: dt.date | None = None
    hall_ticket_no: str | None = Field(default=None, max_length=50)
    is_best_attempt: bool = False

    @field_validator(
        "theory_marks",
        "theory_max",
        "practical_marks",
        "practical_max",
        "ia_marks",
        "ia_max",
    )
    @classmethod
    def _quantize_marks(cls, v: Decimal | None) -> Decimal | None:
        return quantize_marks_decimal(v)

    @model_validator(mode="after")
    def validate_marks(self) -> "BoardExamAttemptCreate":
        if (
            self.theory_marks is None
            and self.practical_marks is None
            and self.ia_marks is None
        ):
            raise ValueError(
                "at least one of theory_marks, practical_marks, or ia_marks must be "
                "provided"
            )
        if self.theory_marks is not None:
            if self.theory_marks < 0:
                raise ValueError("theory_marks must be >= 0")
            if self.theory_marks > self.theory_max:
                raise ValueError("theory_marks must not exceed theory_max")
        if self.practical_marks is not None:
            if self.practical_marks < 0:
                raise ValueError("practical_marks must be >= 0")
            if self.practical_max is not None and self.practical_marks > self.practical_max:
                raise ValueError("practical_marks must not exceed practical_max")
        if self.ia_marks is not None:
            if self.ia_marks < 0:
                raise ValueError("ia_marks must be >= 0")
            if self.ia_marks > self.ia_max:
                raise ValueError("ia_marks must not exceed ia_max")
        return self


class BoardExamAttemptUpdate(BaseModel):
    theory_marks: Decimal | None = None
    theory_max: Decimal | None = Field(default=None, gt=0)
    practical_marks: Decimal | None = None
    practical_max: Decimal | None = Field(default=None, gt=0)
    ia_marks: Decimal | None = None
    ia_max: Decimal | None = Field(default=None, gt=0)
    is_pass: bool | None = None
    result_date: dt.date | None = None
    hall_ticket_no: str | None = Field(default=None, max_length=50)
    is_best_attempt: bool | None = None

    @field_validator(
        "theory_marks",
        "theory_max",
        "practical_marks",
        "practical_max",
        "ia_marks",
        "ia_max",
    )
    @classmethod
    def _quantize_marks(cls, v: Decimal | None) -> Decimal | None:
        return quantize_marks_decimal(v)


class BoardExamAttemptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    student_id: int
    academic_year_id: int
    subject_id: int
    puc_year: int
    attempt_number: int
    theory_marks: Decimal | None
    theory_max: Decimal
    practical_marks: Decimal | None
    practical_max: Decimal | None
    ia_marks: Decimal | None
    ia_max: Decimal
    total_marks: Decimal
    total_max: Decimal
    is_pass: bool | None
    result_date: dt.date | None
    hall_ticket_no: str | None
    is_best_attempt: bool
    created_at: dt.datetime
    updated_at: dt.datetime


# ---------------------------------------------------------------------------
# PucPracticalRecord
# ---------------------------------------------------------------------------

class PracticalRecordCreate(BaseModel):
    student_id: int
    academic_year_id: int
    subject_id: int
    experiment_number: int | None = Field(default=None, ge=1)
    experiment_name: str | None = Field(default=None, max_length=255)
    date_conducted: dt.date | None = None
    marks_obtained: Decimal | None = None
    max_marks: Decimal | None = Field(default=None, gt=0)
    record_submitted: bool = False
    viva_marks: Decimal | None = None
    examiner_type: PucExaminerType | None = None
    remarks: str | None = None

    @field_validator("marks_obtained", "max_marks", "viva_marks")
    @classmethod
    def _quantize_marks(cls, v: Decimal | None) -> Decimal | None:
        return quantize_marks_decimal(v)

    @model_validator(mode="after")
    def validate_marks(self) -> "PracticalRecordCreate":
        if self.marks_obtained is not None and self.max_marks is not None:
            if self.marks_obtained < 0:
                raise ValueError("marks_obtained must be >= 0")
            if self.marks_obtained > self.max_marks:
                raise ValueError("marks_obtained must not exceed max_marks")
        if self.viva_marks is not None and self.viva_marks < 0:
            raise ValueError("viva_marks must be >= 0")
        return self


class PracticalRecordUpdate(BaseModel):
    experiment_number: int | None = Field(default=None, ge=1)
    experiment_name: str | None = Field(default=None, max_length=255)
    date_conducted: dt.date | None = None
    marks_obtained: Decimal | None = None
    max_marks: Decimal | None = Field(default=None, gt=0)
    record_submitted: bool | None = None
    viva_marks: Decimal | None = None
    examiner_type: PucExaminerType | None = None
    remarks: str | None = None

    @field_validator("marks_obtained", "max_marks", "viva_marks")
    @classmethod
    def _quantize_marks(cls, v: Decimal | None) -> Decimal | None:
        return quantize_marks_decimal(v)


class PracticalRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    student_id: int
    academic_year_id: int
    subject_id: int
    experiment_number: int | None
    experiment_name: str | None
    date_conducted: dt.date | None
    marks_obtained: Decimal | None
    max_marks: Decimal | None
    record_submitted: bool
    viva_marks: Decimal | None
    examiner_type: str | None
    remarks: str | None
    created_at: dt.datetime
    updated_at: dt.datetime


__all__ = [
    "PucExaminerType",
    "PucYear",
    "AttemptNumber",
    "BoardExamAttemptCreate",
    "BoardExamAttemptUpdate",
    "BoardExamAttemptResponse",
    "PracticalRecordCreate",
    "PracticalRecordUpdate",
    "PracticalRecordResponse",
]
