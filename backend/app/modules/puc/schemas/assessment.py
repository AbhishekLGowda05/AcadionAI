from __future__ import annotations

import datetime as dt
import re
from collections import defaultdict
from decimal import Decimal
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.modules.puc.schemas.constants import quantize_marks_decimal

_COMPONENT_KEY_RE = re.compile(r"^[a-z0-9_]+$")
_IA_TOTAL_WEIGHTAGE_MAX = Decimal("20")


def _validate_component_key(v: str) -> str:
    if not _COMPONENT_KEY_RE.match(v):
        raise ValueError("component_key must match ^[a-z0-9_]+$")
    return v


# ---------------------------------------------------------------------------
# PucIaConfig
# ---------------------------------------------------------------------------

class IaConfigCreate(BaseModel):
    academic_year_id: int
    subject_id: int | None = None
    component_key: str = Field(max_length=50)
    display_name: str = Field(min_length=1, max_length=100)
    max_marks: Decimal = Field(gt=0)
    weightage: Decimal = Field(gt=0)
    display_order: int = Field(default=0, ge=0)
    is_active: bool = True

    @field_validator("component_key")
    @classmethod
    def validate_key(cls, v: str) -> str:
        return _validate_component_key(v)

    @field_validator("max_marks")
    @classmethod
    def _quantize_max_marks(cls, v: Decimal) -> Decimal:
        q = quantize_marks_decimal(v)
        return q if q is not None else v


class IaConfigUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    max_marks: Decimal | None = Field(default=None, gt=0)
    weightage: Decimal | None = Field(default=None, gt=0)
    display_order: int | None = Field(default=None, ge=0)
    is_active: bool | None = None

    @field_validator("max_marks")
    @classmethod
    def _quantize_max_marks(cls, v: Decimal | None) -> Decimal | None:
        return quantize_marks_decimal(v)


class IaConfigResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    academic_year_id: int
    subject_id: int | None
    component_key: str
    display_name: str
    max_marks: Decimal
    weightage: Decimal
    display_order: int
    is_active: bool
    created_at: dt.datetime
    updated_at: dt.datetime


# subject_id = None means global IA config rows. Weightage validation groups by
# subject_id, including None, so global configs share one cap separate from
# per-subject totals.
class IaConfigListCreate(BaseModel):
    """Batch create IA configs — validates total weightage per subject <= 20."""

    configs: list[IaConfigCreate] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_total_weightage_per_subject(self) -> "IaConfigListCreate":
        by_subject: dict[int | None, Decimal] = defaultdict(Decimal)
        for cfg in self.configs:
            by_subject[cfg.subject_id] += cfg.weightage
        overages = {
            sid: total
            for sid, total in by_subject.items()
            if total > _IA_TOTAL_WEIGHTAGE_MAX
        }
        if overages:
            msgs = [
                f"subject_id={sid}: {total} > {_IA_TOTAL_WEIGHTAGE_MAX}"
                for sid, total in overages.items()
            ]
            raise ValueError(
                "total IA weightage per subject must not exceed "
                f"{_IA_TOTAL_WEIGHTAGE_MAX}: {'; '.join(msgs)}"
            )
        return self


# ---------------------------------------------------------------------------
# PucInternalAssessment
# ---------------------------------------------------------------------------

class InternalAssessmentCreate(BaseModel):
    student_id: int
    academic_year_id: int
    subject_id: int
    component_key: str = Field(max_length=50)
    max_marks: Decimal = Field(gt=0)
    marks_obtained: Decimal | None = None
    assessment_date: dt.date | None = None
    assessed_by: UUID | None = None
    remarks: str | None = None

    @field_validator("component_key")
    @classmethod
    def validate_key(cls, v: str) -> str:
        return _validate_component_key(v)

    @field_validator("max_marks", "marks_obtained")
    @classmethod
    def _quantize_marks(cls, v: Decimal | None) -> Decimal | None:
        return quantize_marks_decimal(v)

    @model_validator(mode="after")
    def validate_marks(self) -> "InternalAssessmentCreate":
        if self.marks_obtained is not None:
            if self.marks_obtained < 0:
                raise ValueError("marks_obtained must be >= 0")
            if self.marks_obtained > self.max_marks:
                raise ValueError("marks_obtained must not exceed max_marks")
        return self


class InternalAssessmentUpdate(BaseModel):
    marks_obtained: Decimal | None = None
    assessment_date: dt.date | None = None
    assessed_by: UUID | None = None
    remarks: str | None = None
    is_locked: bool | None = None

    @field_validator("marks_obtained")
    @classmethod
    def _quantize_marks(cls, v: Decimal | None) -> Decimal | None:
        return quantize_marks_decimal(v)


class InternalAssessmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    student_id: int
    academic_year_id: int
    subject_id: int
    component_key: str
    max_marks: Decimal
    marks_obtained: Decimal | None
    assessment_date: dt.date | None
    assessed_by: UUID | None
    remarks: str | None
    is_locked: bool
    last_modified_by: UUID | None
    change_log: list[dict[str, Any]] | None
    created_at: dt.datetime
    updated_at: dt.datetime


# ---------------------------------------------------------------------------
# PucEligibilitySnapshot
# ---------------------------------------------------------------------------


class EligibilitySnapshotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    student_id: int
    academic_year_id: int
    subject_id: int
    snapshot_date: dt.date
    total_theory_sessions: int
    attended_theory_sessions: int
    theory_attendance_pct: Decimal
    total_practical_sessions: int | None
    attended_practical_sessions: int | None
    practical_attendance_pct: Decimal | None
    ia_marks_frozen: Decimal | None
    # Phase 0 field — now a generated column: COALESCE(overridden_eligible, computed_eligible)
    is_eligible: bool
    ineligibility_reason: str | None
    # Phase 1: override fields
    computed_eligible: bool
    overridden_eligible: bool | None
    override_reason: str | None
    override_by: UUID | None
    created_at: dt.datetime


class EligibilityOverrideRequest(BaseModel):
    overridden_eligible: bool
    override_reason: str = Field(min_length=1, max_length=500)


# ---------------------------------------------------------------------------
# PucPracticalRecord
# ---------------------------------------------------------------------------

_EXAMINER_TYPES = ("internal", "external")


class PracticalRecordCreate(BaseModel):
    student_id: int
    academic_year_id: int
    subject_id: int
    experiment_number: int | None = Field(default=None, ge=1)
    experiment_name: str | None = Field(default=None, max_length=255)
    date_conducted: dt.date | None = None
    marks_obtained: Decimal | None = Field(default=None, ge=0)
    max_marks: Decimal | None = Field(default=None, gt=0)
    record_submitted: bool = False
    viva_marks: Decimal | None = Field(default=None, ge=0)
    examiner_type: str | None = None
    remarks: str | None = None

    @field_validator("marks_obtained", "max_marks", "viva_marks")
    @classmethod
    def _quantize_marks(cls, v: Decimal | None) -> Decimal | None:
        return quantize_marks_decimal(v)

    @field_validator("examiner_type")
    @classmethod
    def _validate_examiner_type(cls, v: str | None) -> str | None:
        if v is not None and v not in _EXAMINER_TYPES:
            raise ValueError(f"examiner_type must be one of {_EXAMINER_TYPES}")
        return v

    @model_validator(mode="after")
    def validate_marks(self) -> "PracticalRecordCreate":
        if self.marks_obtained is not None:
            if self.max_marks is None:
                raise ValueError("max_marks required when marks_obtained is provided")
            if self.marks_obtained > self.max_marks:
                raise ValueError("marks_obtained must not exceed max_marks")
        return self


class PracticalRecordUpdate(BaseModel):
    experiment_name: str | None = Field(default=None, max_length=255)
    date_conducted: dt.date | None = None
    marks_obtained: Decimal | None = Field(default=None, ge=0)
    max_marks: Decimal | None = Field(default=None, gt=0)
    record_submitted: bool | None = None
    viva_marks: Decimal | None = Field(default=None, ge=0)
    examiner_type: str | None = None
    remarks: str | None = None

    @field_validator("marks_obtained", "max_marks", "viva_marks")
    @classmethod
    def _quantize_marks(cls, v: Decimal | None) -> Decimal | None:
        return quantize_marks_decimal(v)

    @field_validator("examiner_type")
    @classmethod
    def _validate_examiner_type(cls, v: str | None) -> str | None:
        if v is not None and v not in _EXAMINER_TYPES:
            raise ValueError(f"examiner_type must be one of {_EXAMINER_TYPES}")
        return v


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


class PracticalSummary(BaseModel):
    student_id: int
    subject_id: int
    total_experiments: int
    completed_experiments: int
    records_submitted: int
    average_marks_pct: Decimal | None
    total_viva_marks: Decimal | None


# ---------------------------------------------------------------------------
# IA Computation Result
# ---------------------------------------------------------------------------


class IaComponentDetail(BaseModel):
    component_key: str
    display_name: str
    config_max_marks: Decimal
    marks_obtained: Decimal | None
    weightage: Decimal
    weighted_marks: Decimal | None


class IaComputationResultSchema(BaseModel):
    student_id: int
    subject_id: int
    academic_year_id: int
    total_ia_marks: Decimal
    max_possible_marks: Decimal
    components: list[IaComponentDetail]
    is_complete: bool


__all__ = [
    "IaConfigCreate",
    "IaConfigUpdate",
    "IaConfigResponse",
    "IaConfigListCreate",
    "InternalAssessmentCreate",
    "InternalAssessmentUpdate",
    "InternalAssessmentResponse",
    "EligibilitySnapshotResponse",
    "EligibilityOverrideRequest",
    "PracticalRecordCreate",
    "PracticalRecordUpdate",
    "PracticalRecordResponse",
    "PracticalSummary",
    "IaComponentDetail",
    "IaComputationResultSchema",
]
