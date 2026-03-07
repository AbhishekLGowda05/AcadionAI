"""
Pydantic models for parsed Excel data.

Every sheet row is parsed into one of these models before transformation.
These are the *intermediate* representation — they are not DB models.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


# ── Helpers ─────────────────────────────────────────────────────────────────

def _coerce_date(v: Any) -> date | None:
    """Accept datetime, date, or ISO-8601 string; return date or None."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, str):
        v = v.strip()
        if not v:
            return None
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d"):
            try:
                return datetime.strptime(v, fmt).date()
            except ValueError:
                continue
    return None


# ── School Information ──────────────────────────────────────────────────────

class SchoolInfoRow(BaseModel):
    school_name: str
    address: str
    city: str
    state: str
    pin_code: str
    phone: str | None = None
    email: str
    website: str | None = None
    board: str | None = None
    affiliation_number: str | None = None
    udise_code: str | None = None
    principal_name: str | None = None
    principal_email: str | None = None
    principal_phone: str | None = None

    @field_validator("pin_code", mode="before")
    @classmethod
    def coerce_pin(cls, v: Any) -> str:
        return str(int(v)) if isinstance(v, float) else str(v).strip()


class AcademicYearRow(BaseModel):
    name: str
    start_date: date
    end_date: date
    is_active: bool = True

    @field_validator("start_date", "end_date", mode="before")
    @classmethod
    def coerce_date(cls, v: Any) -> date | None:
        return _coerce_date(v)


# ── Subjects ────────────────────────────────────────────────────────────────

class SubjectRow(BaseModel):
    name: str
    subject_type: str  # Language, Core, Lab, Leisure
    is_language: bool = False
    is_elective: bool = False
    is_compulsory: bool = True
    language_level: int | None = None  # 1, 2, or 3


# ── Teachers / Staff ───────────────────────────────────────────────────────

class TeacherRow(BaseModel):
    name: str
    mobile: str | None = None
    qualification: str | None = None
    specialization: str | None = None
    subjects_taught: str | None = None  # comma-separated
    join_date: date | None = None
    staff_type: str = "Teaching"  # Teaching / Non-Teaching
    department: str | None = None

    @field_validator("join_date", mode="before")
    @classmethod
    def coerce_date(cls, v: Any) -> date | None:
        return _coerce_date(v)

    @field_validator("mobile", mode="before")
    @classmethod
    def coerce_mobile(cls, v: Any) -> str | None:
        if v is None:
            return None
        s = str(v).strip()
        if not s or s.lower() in ("null", "none", "na", "n/a", "-"):
            return None
        if "." in s:
            try:
                return str(int(float(s)))
            except (ValueError, OverflowError):
                return s
        return s


# ── Classes ─────────────────────────────────────────────────────────────────

class ClassRow(BaseModel):
    class_name: str
    section: str = "A"
    class_teacher_name: str | None = None
    max_students: int = 40
    room_number: str | None = None


# ── Class Subjects ──────────────────────────────────────────────────────────

class ClassSubjectRow(BaseModel):
    class_name: str
    section: str = "A"
    subject_name: str
    teacher_name: str | None = None
    periods_per_week: int | None = None


# ── Students ────────────────────────────────────────────────────────────────

class StudentRow(BaseModel):
    admission_number: str | None = None
    name: str
    class_label: str
    section: str = "A"
    roll_number: str | None = None
    date_of_birth: date | None = None
    gender: str | None = None
    date_of_admission: date | None = None
    father_name: str | None = None
    father_mobile: str | None = None
    mother_name: str | None = None
    mother_mobile: str | None = None
    address: str | None = None
    email: str | None = None
    blood_group: str | None = None

    @field_validator("date_of_birth", "date_of_admission", mode="before")
    @classmethod
    def coerce_date(cls, v: Any) -> date | None:
        return _coerce_date(v)

    @field_validator("admission_number", "roll_number", mode="before")
    @classmethod
    def coerce_str(cls, v: Any) -> str | None:
        if v is None:
            return None
        s = str(v).strip()
        return s if s else None

    @field_validator("father_mobile", "mother_mobile", mode="before")
    @classmethod
    def coerce_mobile(cls, v: Any) -> str | None:
        if v is None:
            return None
        s = str(v).strip()
        if not s or s.lower() in ("null", "none", "na", "n/a", "-"):
            return None
        if "." in s:
            try:
                return str(int(float(s)))
            except (ValueError, OverflowError):
                return s
        return s


# ── Exams ───────────────────────────────────────────────────────────────────

class ExamRow(BaseModel):
    exam_name: str
    description: str | None = None
    total_marks: float | None = None
    passing_marks: float | None = None
    start_date: date | None = None
    end_date: date | None = None

    @field_validator("start_date", "end_date", mode="before")
    @classmethod
    def coerce_date(cls, v: Any) -> date | None:
        return _coerce_date(v)


# ── Fee Components ──────────────────────────────────────────────────────────

class FeeComponentRow(BaseModel):
    name: str
    category: str | None = None
    recurrence_type: str = "Annual"
    default_amount: float = 0.0
    is_refundable: bool = False
    description: str | None = None


# ── Financial Settings ──────────────────────────────────────────────────────

class FinancialSettingsRow(BaseModel):
    academic_year_start: date | None = None
    academic_year_end: date | None = None
    payment_term: str = "Quarterly"
    late_fee_enabled: bool = False
    gst_applicable: bool = False

    @field_validator("academic_year_start", "academic_year_end", mode="before")
    @classmethod
    def coerce_date(cls, v: Any) -> date | None:
        return _coerce_date(v)


# ── Discount ────────────────────────────────────────────────────────────────

class DiscountRow(BaseModel):
    student_name: str | None = None
    admission_number: str | None = None
    discount_type: str = "FLAT"
    amount: float = 0.0
    applicable_components: str = "ALL"


# ── Payment Term Overrides ──────────────────────────────────────────────────

class PaymentTermOverrideRow(BaseModel):
    admission_number: str | None = None
    student_name: str | None = None
    payment_term: str = "Quarterly"   # YEARLY / QUARTERLY / MONTHLY
    reason: str | None = None


# ── School Events / Holidays ───────────────────────────────────────────────

class HolidayRow(BaseModel):
    title: str
    start_date: date
    end_date: date | None = None
    description: str | None = None

    @field_validator("start_date", "end_date", mode="before")
    @classmethod
    def coerce_date(cls, v: Any) -> date | None:
        return _coerce_date(v)


# ── Aggregate parsed output ────────────────────────────────────────────────

class ParsedAcademicData(BaseModel):
    school_info: SchoolInfoRow
    academic_year: AcademicYearRow
    subjects: list[SubjectRow] = Field(default_factory=list)
    teachers: list[TeacherRow] = Field(default_factory=list)
    classes: list[ClassRow] = Field(default_factory=list)
    class_subjects: list[ClassSubjectRow] = Field(default_factory=list)
    students: list[StudentRow] = Field(default_factory=list)
    exams: list[ExamRow] = Field(default_factory=list)
    holidays: list[HolidayRow] = Field(default_factory=list)


class ParsedFinancialData(BaseModel):
    settings: FinancialSettingsRow
    fee_components: list[FeeComponentRow] = Field(default_factory=list)
    discounts: list[DiscountRow] = Field(default_factory=list)
    payment_term_overrides: list[PaymentTermOverrideRow] = Field(default_factory=list)
