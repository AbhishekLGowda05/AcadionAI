"""
FoundationalSkillEntry Schemas — API Contracts (Enterprise-Grade)

Skill-based assessment for pre-primary students (Nursery through UKG,
and optionally Class 1-2). NEP 2020 and CBSE mandate no marks or grades
for these grade levels — only skill checklists with ratings.

Strict validation:
  - Literal enum for rating (matching DB enum / check constraint)
  - extra="forbid" on all input schemas
  - String length constraints on all text fields
  - Bounded bulk entry sizes

Aligned with:
  - Model:  app.modules.academic.models.foundational_skill_entries.FoundationalSkillEntry
  - Table:  foundational_skill_entries
"""

from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# ── Skill Rating (matching DB enum / check constraint) ───────────────

SkillRating = Literal[
    "achieved", "in_progress", "not_yet",
    "excellent", "good", "satisfactory", "needs_improvement",
]


# ======================================================================
# Create
# ======================================================================

class FoundationalSkillEntryCreate(BaseModel):
    """Payload for creating a single skill entry for a pre-primary student."""

    model_config = ConfigDict(extra="forbid")

    student_id: int = Field(..., description="FK to students.student_id")
    academic_year_id: int = Field(..., description="FK to academic_years.id")
    exam_id: int | None = Field(
        default=None,
        description="FK to exams.id — the assessment period this belongs to",
    )
    class_id: int | None = Field(
        default=None,
        description="FK to classes.class_id — for filtering by class",
    )
    skill_domain: str = Field(
        ..., min_length=1, max_length=150,
        description="e.g. 'Physical Development', 'Cognitive Development', "
                    "'Language & Literacy', 'Socio-Emotional & Ethical'",
    )
    skill_name: str = Field(
        ..., min_length=1, max_length=255,
        description="e.g. 'Can hold pencil correctly', 'Recognizes numbers 1-10'",
    )
    rating: SkillRating = Field(
        ..., description="Assessment rating for this skill",
    )
    teacher_remarks: str | None = Field(
        default=None, max_length=2000,
        description="Optional teacher observation for this specific skill",
    )

    @field_validator("skill_domain", "skill_name", mode="before")
    @classmethod
    def _strip_skill_text(cls, v: str) -> str:
        if not isinstance(v, str):
            return v
        s = v.strip()
        if not s:
            msg = "skill_domain and skill_name cannot be empty or whitespace-only"
            raise ValueError(msg)
        return s


# ======================================================================
# Update
# ======================================================================

class FoundationalSkillEntryUpdate(BaseModel):
    """Partial update for a skill entry."""

    model_config = ConfigDict(extra="forbid")

    rating: SkillRating | None = Field(default=None)
    teacher_remarks: str | None = Field(default=None, max_length=2000)


# ======================================================================
# Response
# ======================================================================

class FoundationalSkillEntryResponse(BaseModel):
    """Full representation of a skill entry."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    school_id: int
    student_id: int
    academic_year_id: int
    exam_id: int | None
    class_id: int | None
    skill_domain: str
    skill_name: str
    rating: SkillRating
    teacher_remarks: str | None
    created_at: dt.datetime | None
    updated_at: dt.datetime | None


# ======================================================================
# Bulk Entry (primary usage — teachers fill entire checklists)
# ======================================================================

class FoundationalSkillBulkEntry(BaseModel):
    """Single entry in a bulk skill assessment."""

    model_config = ConfigDict(extra="forbid")

    student_id: int = Field(...)
    skill_domain: str = Field(..., min_length=1, max_length=150)
    skill_name: str = Field(..., min_length=1, max_length=255)
    rating: SkillRating = Field(...)
    teacher_remarks: str | None = Field(default=None, max_length=2000)

    @field_validator("skill_domain", "skill_name", mode="before")
    @classmethod
    def _strip_skill_text(cls, v: str) -> str:
        if not isinstance(v, str):
            return v
        s = v.strip()
        if not s:
            msg = "skill_domain and skill_name cannot be empty or whitespace-only"
            raise ValueError(msg)
        return s


class FoundationalSkillBulkCreate(BaseModel):
    """Payload for bulk skill entry — a teacher fills a full checklist.

    Duplicate guard: unique (student_id, skill_domain, skill_name) per request
    after trim + case-fold (see _no_duplicate_skill_rows).
    """

    model_config = ConfigDict(extra="forbid")

    academic_year_id: int = Field(...)
    exam_id: int | None = Field(default=None)
    class_id: int | None = Field(default=None)
    entries: list[FoundationalSkillBulkEntry] = Field(
        ..., min_length=1, max_length=500,
        description="List of skill entries for one or more students",
    )

    @model_validator(mode="after")
    def _no_duplicate_skill_rows(self) -> "FoundationalSkillBulkCreate":
        seen: set[tuple[int, str, str]] = set()
        for row in self.entries:
            key = (
                row.student_id,
                row.skill_domain.strip().casefold(),
                row.skill_name.strip().casefold(),
            )
            if key in seen:
                msg = (
                    "Duplicate skill entry for the same "
                    f"student_id={row.student_id}, "
                    f"skill_domain={row.skill_domain!r}, skill_name={row.skill_name!r}"
                )
                raise ValueError(msg)
            seen.add(key)
        return self


# ======================================================================
# Grouped Response (for report card rendering)
# ======================================================================

class SkillDomainGroup(BaseModel):
    """Skills grouped by domain for a single student — used in report card rendering."""

    model_config = ConfigDict(from_attributes=True)

    skill_domain: str
    skills: list[FoundationalSkillEntryResponse] = Field(default_factory=list)


class StudentSkillReport(BaseModel):
    """Complete skill assessment for a student, grouped by domain."""

    model_config = ConfigDict(from_attributes=True)

    student_id: int
    student_name: str | None = None
    exam_id: int | None
    domains: list[SkillDomainGroup] = Field(default_factory=list)
