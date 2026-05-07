from __future__ import annotations

import datetime as dt
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.puc.schemas.constants import (
    PucPartType,
    PucSubjectRole,
    quantize_marks_decimal,
)

_LANGUAGE_ROLES = {"language_1", "language_2"}
_OPTIONAL_ROLES = {"optional_1", "optional_2", "optional_3", "optional_4"}


class CombinationSubjectCreate(BaseModel):
    subject_id: int
    part: PucPartType
    subject_role: PucSubjectRole
    has_practical: bool = False
    theory_max_marks: Decimal = Field(default=Decimal("70"), gt=0)
    practical_max_marks: Decimal | None = Field(default=None, gt=0)
    ia_max_marks: Decimal = Field(default=Decimal("20"), gt=0)
    periods_per_week: int = Field(default=5, ge=1)

    @field_validator("theory_max_marks", "practical_max_marks", "ia_max_marks")
    @classmethod
    def _quantize_marks(cls, v: Decimal | None) -> Decimal | None:
        return quantize_marks_decimal(v)

    @model_validator(mode="after")
    def validate_part_subject_role(self) -> "CombinationSubjectCreate":
        if self.subject_role in _LANGUAGE_ROLES and self.part != "part_i":
            raise ValueError(
                "subject_role language_1 and language_2 require part to be part_i"
            )
        if self.subject_role in _OPTIONAL_ROLES and self.part != "part_ii":
            raise ValueError(
                "subject_role optional_1..optional_4 require part to be part_ii"
            )
        return self


class CombinationSubjectUpdate(BaseModel):
    has_practical: bool | None = None
    theory_max_marks: Decimal | None = Field(default=None, gt=0)
    practical_max_marks: Decimal | None = Field(default=None, gt=0)
    ia_max_marks: Decimal | None = Field(default=None, gt=0)
    periods_per_week: int | None = Field(default=None, ge=1)

    @field_validator("theory_max_marks", "practical_max_marks", "ia_max_marks")
    @classmethod
    def _quantize_marks(cls, v: Decimal | None) -> Decimal | None:
        return quantize_marks_decimal(v)


class CombinationSubjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    combination_id: int
    subject_id: int
    part: str
    subject_role: str
    has_practical: bool
    theory_max_marks: Decimal
    practical_max_marks: Decimal | None
    ia_max_marks: Decimal
    periods_per_week: int
    created_at: dt.datetime


class CombinationCreate(BaseModel):
    academic_year_id: int
    stream_id: int
    code: str = Field(min_length=1, max_length=10)
    name: str = Field(min_length=1, max_length=100)
    is_sanctioned: bool = True
    max_students: int | None = Field(default=None, ge=1)
    subjects: list[CombinationSubjectCreate] = Field(min_length=6, max_length=6)

    @model_validator(mode="after")
    def validate_subject_composition(self) -> "CombinationCreate":
        roles = [s.subject_role for s in self.subjects]
        language_roles = [r for r in roles if r in _LANGUAGE_ROLES]
        optional_roles = [r for r in roles if r in _OPTIONAL_ROLES]
        if len(language_roles) != 2:
            raise ValueError(
                "combination must have exactly 2 language subjects "
                "(language_1 and language_2)"
            )
        if "language_1" not in roles or "language_2" not in roles:
            raise ValueError("combination must include both language_1 and language_2")
        if len(optional_roles) != 4:
            raise ValueError("combination must have exactly 4 optional subjects")
        if len(set(roles)) != 6:
            raise ValueError("each subject_role must be unique within a combination")
        return self


class CombinationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_sanctioned: bool | None = None
    max_students: int | None = Field(default=None, ge=1)
    is_active: bool | None = None


class CombinationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int
    stream_id: int
    code: str
    name: str
    is_sanctioned: bool
    max_students: int | None
    is_active: bool
    created_at: dt.datetime
    updated_at: dt.datetime
    combination_subjects: list[CombinationSubjectResponse] = []


__all__ = [
    "PucPartType",
    "PucSubjectRole",
    "CombinationSubjectCreate",
    "CombinationSubjectUpdate",
    "CombinationSubjectResponse",
    "CombinationCreate",
    "CombinationUpdate",
    "CombinationResponse",
]
