# Academic Module — Full Structural & Functional Audit

> **Originally Generated:** 2025-07-14  
> **Last Updated:** 2026-03-08 — reflects TASK 0–4 implementation changes  
> **Scope:** `backend/app/modules/academic/`  
> **System:** Multi-tenant, AI-powered School ERP (FastAPI + SQLAlchemy 2.0 + PostgreSQL/Supabase)  
> **Audit type:** Analysis and documentation — updated to reflect post-implementation state.

---

## Changelog (2026-03-08)

The following changes were made to the academic module after the initial audit:

| Task | Scope | Summary |
|------|-------|---------|
| **TASK 0** | `models/class_subjects.py` | Fixed duplicate `class_` relationship (M-1). Removed the `lazy="select"` definition; kept the correct one with `back_populates="class_subjects"` and `lazy="noload"`. |
| **TASK 1** | `schemas/classes.py`, `schemas/subjects.py`, `schemas/exams.py`, `schemas/marks.py`, `schemas/__init__.py` | Added 17 new Pydantic v2 schemas for bulk operations, analytics KPIs, and read-model responses. |
| **TASK 2** | `repositories.py` | Added 11 new async repository methods across `SubjectRepository`, `ClassRepository`, `ExamRepository`, and `MarkRepository`. Added top-level imports for `Student`, `Profile`, `Teacher`, and `sa_case`. Removed 3 redundant local `sa_case` imports. |
| **TASK 3** | `services.py` | Added 11 new service methods mirroring the new repository methods across `SubjectService`, `ClassService`, `ExamService`, and `MarkService`. |
| **TASK 4** | `app/api/v1/academic.py` | Added 15 new HTTP endpoints (bulk creates, analytics, class/subject relationships, KPI dashboards). API file grew from 589 → 3 287 lines. Total endpoints in file now **60+** (all phases now covered). |

---

## Table of Contents

1. [High-Level Overview](#1-high-level-overview)
2. [Data Model Documentation](#2-data-model-documentation)
3. [Repository Layer Analysis](#3-repository-layer-analysis)
4. [Service Layer Analysis](#4-service-layer-analysis)
5. [API / Endpoint Coverage](#5-api--endpoint-coverage)
6. [Test Coverage Analysis](#6-test-coverage-analysis)
7. [Feature Coverage Checklist](#7-feature-coverage-checklist)
8. [Architecture Risk Assessment](#8-architecture-risk-assessment)
9. [Security & Multi-Tenant Audit](#9-security--multi-tenant-audit)
10. [Missing Capabilities](#10-missing-capabilities)
11. [Overall Scores & Top Improvements](#11-overall-scores--top-improvements)

---

## 1. High-Level Overview

### 1.1 Module Purpose

The Academic module is the foundational domain module of the School ERP. It models the entire academic lifecycle of a school — from organizational structure (streams, classes, subjects) through curriculum planning, examination management, grading, objective assessments, and final report-card generation.

### 1.2 Architecture

```
API Layer           → app/api/v1/academic.py       (3 287 lines, 60+ endpoints)
                       ↓
Service Layer       → modules/academic/services.py  (3 775 lines, 26 services)
                       ↓
Repository Layer    → modules/academic/repositories.py (4 228 lines, 27 repos)
                       ↓
ORM Models          → modules/academic/models/      (18 files, 28 models)
                       ↓
Database            → PostgreSQL (Supabase)
```

The module follows a strict **Repository → Service → API** pattern. All repositories extend a generic `BaseRepository[ModelT]` (562 lines in `app/db/base_repository.py`). Services encapsulate business logic and delegate persistence to repositories. The API layer handles HTTP concerns, authentication, and role enforcement.

### 1.3 Development Phases

The module is organized into **5 development phases** (documented in `models/__init__.py`):

| Phase | Name | Status |
|-------|------|--------|
| Phase 1 | Academic Structure (Streams, Subjects, Classes, Periods) | ✅ Models + Repos + Services + **API + Tests** |
| Phase 2 | Curriculum & Teaching Plans | ✅ Models + Repos + Services + Tests + **API** |
| Phase 3 | Exams, Marks, & Grading | ✅ Models + Repos + Services + Tests + **API** |
| Phase 4 | Objective Exams | ✅ Models + Repos + Services + Tests + **API** |
| Phase 5 | Assessments & Report Cards | ✅ Models + Repos + Services + Tests + **API** |

### 1.4 File Inventory

| File / Directory | Lines | Purpose |
|---|---|---|
| `models/` (18 files + `__init__.py`) | ~1 800 | SQLAlchemy ORM models |
| `repositories.py` | 4 228 | 27 repository classes (+11 new methods) |
| `services.py` | 3 775 | 26 service classes (+11 new methods) |
| `schemas/` (18 files + `__init__.py`) | ~2 700 | Pydantic v2 request/response schemas (+17 new schemas) |
| `tests/conftest.py` | 915 | Test fixtures & savepoint rollback |
| `tests/test_repositories.py` | 3 817 | 27 repo test classes + cross-cutting suite |
| `tests/test_services.py` | 3 081 | 28 service test classes |
| `api.py` (in module dir) | **0** | **Empty** — unused |
| `app/api/v1/academic.py` | 3 287 | HTTP endpoints (all phases covered) |
| **Total** | **~17 600+** | — |

### 1.5 Key Design Decisions

- **Flush, never commit** — repositories call `session.flush()`. The service layer (or the FastAPI dependency that owns the session) performs `commit`/`rollback`.
- **Multi-tenant via `school_id`** — every entity carries a `school_id` FK to `schools.school_id`. `BaseRepository` injects `WHERE school_id = ?` automatically.
- **Soft-delete supported** — `BaseRepository` can filter `is_deleted = false` automatically; however, **no academic model currently uses `SoftDeleteMixin`** (all set `supports_soft_delete = False`).
- **No in-module router** — the module's own `api.py` is empty; routes live in `app/api/v1/academic.py`.

---

## 2. Data Model Documentation

### 2.1 Model Inventory (28 models)

#### Phase 1 — Academic Structure

| Model | Table | PK | Key Columns | Relationships |
|-------|-------|-----|-------------|---------------|
| `Stream` | `streams` | `stream_id` (UUID) | `school_id`, `name`, `description` | → `stream_subjects`, `classes` |
| `Subject` | `subjects` | `subject_id` (UUID) | `school_id`, `name`, `code`, `subject_type`, `language_level` | → `stream_subjects`, `class_subjects` |
| `StreamSubject` | `stream_subjects` | `stream_subject_id` (UUID) | `stream_id` FK, `subject_id` FK, `is_elective` | → `stream`, `subject` |
| `Class` | `classes` | `class_id` (UUID) | `school_id`, `stream_id` FK, `academic_year_id` FK, `name`, `section`, `grade_level`, `capacity` | → `stream`, `class_subjects`, `class_periods` |
| `ClassSubject` | `class_subjects` | `class_subject_id` (UUID) | `class_id` FK, `subject_id` FK, `teacher_id` FK | → `subject`, `class_` (⚠️ **duplicate relationship — see §8**) |
| `ClassPeriod` | `class_periods` | `period_id` (UUID) | `class_id` FK, `period_number`, `start_time`, `end_time`, `day_of_week` | → `class_` |

#### Phase 2 — Curriculum & Teaching

| Model | Table | PK | Key Columns | Relationships |
|-------|-------|-----|-------------|---------------|
| `CurriculumStructure` | `curriculum_structures` | `curriculum_structure_id` (UUID) | `school_id`, `subject_id` FK, `academic_year_id` FK, `grade_level`, `total_units`, `units` (JSONB) | — |
| `TeachingPlanTemplate` | `teaching_plan_templates` | `template_id` (UUID) | `school_id`, `name`, `subject_id` FK, `grade_level`, `term_structure` (JSONB) | — |
| `TeachingPlan` | `teaching_plans` | `plan_id` (UUID) | `school_id`, `class_subject_id` FK, `academic_year_id` FK, `teacher_id` FK, `status`, `weekly_plan` (JSONB), `milestones` (JSONB) | — |
| `SyllabusCoverage` | `syllabus_coverage` | `coverage_id` (UUID) | `plan_id` FK, `unit_index`, `topic`, `status`, `date_covered`, `teacher_notes` | — |

#### Phase 3 — Exams, Marks, & Grading

| Model | Table | PK | Key Columns | Relationships |
|-------|-------|-----|-------------|---------------|
| `ExamType` | `exam_types` | `exam_type_id` (UUID) | `school_id`, `name`, `weightage`, `is_active` | — |
| `Exam` | `exams` | `exam_id` (UUID) | `school_id`, `exam_type_id` FK, `academic_year_id` FK, `name`, `start_date`, `end_date`, `status` | → `exam_type` |
| `ExamClassMapping` | `exam_class_mappings` | `exam_class_mapping_id` (UUID) | `exam_id` FK, `class_id` FK, `subject_id` FK, `exam_date`, `max_marks`, `pass_marks` | — |
| `Mark` | `marks` | `mark_id` (UUID) | `exam_class_mapping_id` FK, `student_id` FK, `marks_obtained`, `grade`, `is_absent`, `remarks` | — |
| `GradingScale` | `grading_scales` | `grading_scale_id` (UUID) | `school_id`, `name`, `is_default` | → `grade_definitions` |
| `GradeDefinition` | `grade_definitions` | `grade_definition_id` (UUID) | `grading_scale_id` FK, `grade`, `min_percentage`, `max_percentage`, `grade_point`, `description` | — |

#### Phase 4 — Objective Exams

| Model | Table | PK | Key Columns | Relationships |
|-------|-------|-----|-------------|---------------|
| `QuestionBank` | `question_bank` | `question_id` (UUID) | `school_id`, `subject_id` FK, `grade_level`, `question_text`, `question_type`, `options` (JSONB), `correct_answer`, `difficulty_level` | — |
| `ObjectiveExam` | `objective_exams` | `objective_exam_id` (UUID) | `school_id`, `exam_id` FK, `class_id` FK, `subject_id` FK, `duration_minutes`, `total_questions`, `total_marks`, `shuffle_questions`, `status` | — |
| `ObjectiveExamQuestion` | `objective_exam_questions` | `objective_exam_question_id` (UUID) | `objective_exam_id` FK, `question_id` FK, `question_order`, `marks` | — |
| `StudentObjectiveAnswer` | `student_objective_answers` | `answer_id` (BIGINT) | `objective_exam_id`, `student_id`, `question_id` FK, `selected_answer`, `is_correct`, `time_spent_seconds` | ⚠️ **Partitioned** by `objective_exam_id` (HASH, 4 partitions) — **No FK constraints** |
| `ObjectiveExamResult` | `objective_exam_results` | `result_id` (UUID) | `objective_exam_id` FK, `student_id` FK, `total_marks`, `marks_obtained`, `percentage`, `correct_count`, `wrong_count`, `unattempted_count`, `time_taken_seconds` | — |

#### Phase 5 — Assessments & Report Cards

| Model | Table | PK | Key Columns | Relationships |
|-------|-------|-----|-------------|---------------|
| `BaselineAssessment` | `baseline_assessments` | `assessment_id` (UUID) | `school_id`, `name`, `class_id` FK, `subject_id` FK, `academic_year_id` FK, `assessment_date`, `max_score`, `status` | — |
| `BaselineAssessmentScore` | `baseline_assessment_scores` | `score_id` (UUID) | `assessment_id` FK, `student_id` FK, `score_obtained`, `proficiency_level`, `remarks` | — |
| `CoScholasticArea` | `co_scholastic_areas` | `area_id` (UUID) | `school_id`, `name`, `category`, `description`, `max_grade` | — |
| `CoScholasticGrade` | `co_scholastic_grades` | `co_scholastic_grade_id` (UUID) | `area_id` FK, `student_id` FK, `class_id` FK, `academic_year_id` FK, `grade`, `teacher_remarks` | — |
| `ReportCardTemplate` | `report_card_templates` | `template_id` (UUID) | `school_id`, `name`, `academic_year_id` FK, `grade_level`, `template_config` (JSONB), `is_default` | — |
| `StudentReportCard` | `student_report_cards` | `report_card_id` (UUID) | `school_id`, `student_id` FK, `class_id` FK, `academic_year_id` FK, `template_id` FK, `report_data` (JSONB), `status`, `percentage`, `rank`, `overall_grade`, `published_at` | — |

### 2.2 Common Patterns

- **All models**: UUID primary keys (server-default via `gen_random_uuid()`), `school_id` FK, `created_at`/`updated_at` auto-timestamps.
- **JSONB columns**: Used for flexible structures — `units` (Curriculum), `term_structure` / `weekly_plan` / `milestones` (Teaching Plans), `template_config` / `report_data` (Report Cards), `options` (Question Bank). Trade-off: flexibility at the cost of queryability and schema enforcement.
- **No soft-delete in any model** — all hard-delete, which risks data loss and audit-trail gaps.
- **CHECK constraints**: `ClassPeriod` validates `day_of_week IN (0..6)` and `start_time < end_time`. `BaselineAssessmentScore` validates `score_obtained >= 0`. `Mark` validates `marks_obtained >= 0`.
- **Unique constraints**: Stream `(school_id, name)`, Subject `(school_id, code)`, StreamSubject `(stream_id, subject_id)`, ClassSubject `(class_id, subject_id)`, Class `(school_id, name, section, academic_year_id)`, ClassPeriod `(class_id, day_of_week, period_number)`, ExamClassMapping `(exam_id, class_id, subject_id)`, Mark `(exam_class_mapping_id, student_id)`, etc.

### 2.3 Model Issues

| # | Severity | Issue | Location | Status |
|---|----------|-------|----------|--------|
| M-1 | ~~🔴 Bug~~ ✅ **Fixed** | `ClassSubject` previously defined the `class_` relationship **twice** — once with `lazy="select"` and again with `lazy="joined"`. The duplicate `lazy="select"` definition was removed; the correct `back_populates="class_subjects"` / `lazy="noload"` definition remains. | `models/class_subjects.py` | **Resolved (TASK 0)** |
| M-2 | 🟡 Design | `StudentObjectiveAnswer` is a **partitioned table** (HASH on `objective_exam_id`, 4 partitions). PostgreSQL **does not enforce FK constraints** on partitioned tables. Referential integrity relies entirely on application-layer validation. | `models/objective_exams.py` | Open |
| M-3 | 🟡 Design | Heavy JSONB usage (`units`, `weekly_plan`, `milestones`, `template_config`, `report_data`, `options`) with no JSON Schema or DB-level validation. Schema drift is possible. | Multiple models | Open |
| M-4 | 🟡 Gap | No `SoftDeleteMixin` on any model — hard-deletes risk data loss and break audit trails. | All models | Open |
| M-5 | 🟢 Minor | `Subject.language_level` column added via migration but has no CHECK constraint on valid values. | `models/subjects.py` | Open |

---

## 2.4 New Schemas Added (TASK 1)

17 new Pydantic v2 schemas were added across 4 schema files and exported from `schemas/__init__.py`.

### `schemas/classes.py` (4 new schemas)

| Schema | Fields | Purpose |
|--------|--------|---------|
| `ClassStudentResponse` | `student_id: int`, `full_name: str`, `roll_number: str \| None`, `is_active: bool` | Response item for enrolled students list |
| `ClassSummaryResponse` | `class_id`, `name`, `section`, `grade_level`, `student_count`, `subject_count`, `period_count`, `class_teacher_name` | Aggregated class overview |
| `ClassBulkCreate` | `classes: list[ClassCreate]` (min=1, max=50) | Bulk create request |
| `AssignClassTeacherRequest` | `teacher_id: int` | Assign teacher to class |

### `schemas/subjects.py` (2 new schemas)

| Schema | Fields | Purpose |
|--------|--------|---------|
| `SubjectBulkCreate` | `subjects: list[SubjectCreate]` (min=1, max=100) | Bulk create request |
| `SubjectClassResponse` | `class_id`, `class_name`, `section`, `grade_level`, `teacher_name`, `teacher_id` | Classes where a subject is taught |

### `schemas/exams.py` (3 new schemas)

| Schema | Fields | Purpose |
|--------|--------|---------|
| `ExamKPIResponse` | `total_exams`, `draft_count`, `published_count`, `completed_count`, `avg_pass_rate` | KPI dashboard for exams |
| `MarksStatusResponse` | `exam_id`, `class_id`, `expected_count`, `entered_count`, `completion_percentage` | Marks entry completion status |
| `RanklistEntryResponse` | `rank`, `student_id`, `full_name`, `total_marks_obtained`, `total_max_marks`, `percentage` | Single row in a class ranklist |

### `schemas/marks.py` (8 new schemas)

| Schema | Fields | Purpose |
|--------|--------|---------|
| `MarksKPIResponse` | `total_entries`, `school_average`, `overall_pass_rate`, `subjects_below_threshold` | School-wide marks KPI |
| `ClassPerformanceBarItem` | `exam_id`, `exam_name`, `avg_marks`, `student_count` | Single bar in performance chart |
| `ClassPerformanceBarResponse` | `items: list[ClassPerformanceBarItem]` | Bar chart container |
| `StudentProgressionItem` | `exam_id`, `exam_name`, `marks_obtained`, `max_marks`, `percentage` | Single point in progression line |
| `StudentProgressionResponse` | `items: list[StudentProgressionItem]` | Line chart container |
| `SubjectTrendItem` | `exam_id`, `exam_name`, `class_avg`, `highest`, `lowest` | Single point in subject trend |
| `SubjectTrendResponse` | `items: list[SubjectTrendItem]` | Trend chart container |
| `StudentExamMarksResponse` | `subject_id`, `subject_name`, `marks_obtained`, `max_marks`, `is_absent`, `percentage` | Per-subject mark in one exam |

---

## 3. Repository Layer Analysis

### 3.1 Architecture

All 27 repositories extend `BaseRepository[ModelT]` which provides:

| Method | Description |
|--------|-------------|
| `get(pk, school_id)` | Single record lookup |
| `list(school_id, limit, offset, filters)` | Paginated listing |
| `create(data)` | Insert with duplicate detection |
| `update(pk, updates, school_id)` | Update by PK |
| `delete(pk, school_id, hard)` | Soft or hard delete |
| `exists(pk, school_id)` | Existence check |
| `exists_by(**filters)` | Existence by arbitrary columns |
| `count(school_id, filters)` | Row count |
| `bulk_create(items)` | Batch insert |
| `bulk_update(updates)` | Batch update (N+1 loop — see §8) |

### 3.2 Repository Inventory (27 classes)

| # | Repository | Model | `school_id_field` | Custom Methods |
|---|-----------|-------|-------------------|----------------|
| 1 | `StreamRepository` | `Stream` | `school_id` | `get_by_name` |
| 2 | `SubjectRepository` | `Subject` | `school_id` | `get_by_code`, `list_by_type`, **`bulk_create_subjects`** *(new)*, **`list_classes_for_subject`** *(new)* |
| 3 | `StreamSubjectRepository` | `StreamSubject` | **`None`** | `list_by_stream`, `list_by_subject`, `get_by_stream_and_subject` |
| 4 | `ClassRepository` | `Class` | `school_id` | `get_by_name_section_year`, `list_by_stream`, `list_by_year`, `list_by_grade_level`, **`bulk_create_classes`** *(new)*, **`list_students_in_class`** *(new)*, **`get_class_summary`** *(new)* |
| 5 | `ClassSubjectRepository` | `ClassSubject` | **`None`** | `list_by_class`, `list_by_subject`, `list_by_teacher`, `get_by_class_and_subject` |
| 6 | `ClassPeriodRepository` | `ClassPeriod` | **`None`** | `list_by_class`, `list_by_day`, `list_by_class_and_day`, `check_overlap` |
| 7 | `CurriculumStructureRepository` | `CurriculumStructure` | `school_id` | `get_by_subject_year_grade`, `list_by_subject`, `list_by_year` |
| 8 | `TeachingPlanTemplateRepository` | `TeachingPlanTemplate` | `school_id` | `get_by_name`, `list_by_subject`, `list_by_grade_level` |
| 9 | `TeachingPlanRepository` | `TeachingPlan` | `school_id` | `get_by_class_subject_year`, `list_by_teacher`, `list_by_status`, `list_by_class_subject` |
| 10 | `SyllabusCoverageRepository` | `SyllabusCoverage` | **`None`** | `list_by_plan`, `list_by_status`, `list_by_plan_and_status`, `get_by_plan_and_unit` |
| 11 | `ExamTypeRepository` | `ExamType` | `school_id` | `get_by_name`, `list_active` |
| 12 | `ExamRepository` | `Exam` | `school_id` | `get_by_name_year`, `list_by_type`, `list_by_year`, `list_by_status`, **`get_exams_kpi`** *(new)* |
| 13 | `ExamClassMappingRepository` | `ExamClassMapping` | **`None`** | `list_by_exam`, `list_by_class`, `list_by_exam_and_class`, `get_by_exam_class_subject` |
| 14 | `MarkRepository` | `Mark` | **`None`** | `list_by_mapping`, `list_by_student`, `get_by_mapping_student`, `compute_subject_statistics`, `bulk_upsert_marks`, **`get_marks_entry_status`** *(new)*, **`compute_class_ranklist`** *(new)*, **`get_marks_kpi`** *(new)*, **`get_class_exam_performance`** *(new)*, **`get_student_subject_progression`** *(new)*, **`get_class_subject_trend`** *(new)*, **`get_student_exam_marks`** *(new)* |
| 15 | `GradingScaleRepository` | `GradingScale` | `school_id` | `get_default`, `set_default` |
| 16 | `GradeDefinitionRepository` | `GradeDefinition` | **`None`** | `list_by_scale`, `get_for_percentage` |
| 17 | `QuestionBankRepository` | `QuestionBank` | `school_id` | `list_by_subject`, `list_by_difficulty`, `list_by_type`, `search_questions` |
| 18 | `ObjectiveExamRepository` | `ObjectiveExam` | `school_id` | `list_by_exam`, `list_by_class`, `list_by_status` |
| 19 | `ObjectiveExamQuestionRepository` | `ObjectiveExamQuestion` | **`None`** | `list_by_exam`, `get_by_exam_and_question`, `bulk_create_questions`, `count_by_exam` |
| 20 | `StudentObjectiveAnswerRepository` | `StudentObjectiveAnswer` | **`None`** | `list_by_exam_student`, `bulk_create_answers`, `get_correctness_summary`, `list_by_exam` |
| 21 | `ObjectiveExamResultRepository` | `ObjectiveExamResult` | **`None`** | `get_by_exam_student`, `list_by_exam`, `list_by_student`, `compute_ranks` |
| 22 | `BaselineAssessmentRepository` | `BaselineAssessment` | `school_id` | `list_by_class`, `list_by_subject`, `list_by_year`, `list_by_status` |
| 23 | `BaselineAssessmentScoreRepository` | `BaselineAssessmentScore` | **`None`** | `list_by_assessment`, `list_by_student`, `get_by_assessment_student`, `proficiency_distribution`, `bulk_create_scores` |
| 24 | `CoScholasticAreaRepository` | `CoScholasticArea` | `school_id` | `list_by_category`, `get_by_name` |
| 25 | `CoScholasticGradeRepository` | `CoScholasticGrade` | **`None`** | `list_by_student`, `list_by_area`, `list_by_class_year`, `get_by_area_student_class_year`, `bulk_create_grades` |
| 26 | `ReportCardTemplateRepository` | `ReportCardTemplate` | `school_id` | `get_default`, `set_default`, `list_by_year` |
| 27 | `StudentReportCardRepository` | `StudentReportCard` | `school_id` | `list_by_student`, `list_by_class_year`, `get_by_student_class_year`, `publish_batch`, `compute_class_ranks` |

### 3.3 New Repository Methods (TASK 2)

#### `SubjectRepository`
| Method | Description |
|--------|-------------|
| `bulk_create_subjects(school_id, items)` | Batch INSERT via `BaseRepository.bulk_create`; returns list of `Subject` ORM objects |
| `list_classes_for_subject(subject_id, school_id)` | JOINs `ClassSubject → Class`, LEFT JOINs `Teacher → Profile` for teacher name; returns list of dicts with `class_id`, `class_name`, `section`, `grade_level`, `teacher_name`, `teacher_id` |

#### `ClassRepository`
| Method | Description |
|--------|-------------|
| `bulk_create_classes(school_id, items)` | Batch INSERT; returns list of `Class` ORM objects |
| `list_students_in_class(class_id, school_id, limit, offset)` | JOINs `Student → Profile` filtering by `current_class_id` and `is_active`; returns list of dicts with `student_id`, `full_name` (concatenated), `roll_number`, `is_active` |
| `get_class_summary(class_id, school_id)` | Subquery counts for students/subjects/periods; JOINs `Teacher → Profile` via `class_teacher_id → teacher_id → user_id`; returns dict with `student_count`, `subject_count`, `period_count`, `class_teacher_name` |

#### `ExamRepository`
| Method | Description |
|--------|-------------|
| `get_exams_kpi(school_id, academic_year_id)` | Uses `sa_case` on `is_published`/`is_active` to count `draft` / `published` / `completed`; computes `avg_pass_rate` via nested `ExamClassMapping`; returns dict |

#### `MarkRepository`
| Method | Description |
|--------|-------------|
| `get_marks_entry_status(exam_id, class_id, school_id)` | Counts expected vs entered marks; returns `completion_percentage` per subject mapping |
| `compute_class_ranklist(exam_id, class_id, school_id)` | Aggregates total marks per student, dense-ranks them; returns list of `{rank, student_id, full_name, total_marks_obtained, total_max_marks, percentage}` |
| `get_marks_kpi(school_id, academic_year_id)` | School-wide `total_entries`, `school_average`, `overall_pass_rate`, `subjects_below_threshold` |
| `get_class_exam_performance(class_id, school_id, subject_id, limit)` | Per-exam average marks for a class+subject over time — bar chart data |
| `get_student_subject_progression(student_id, subject_id, school_id, limit)` | Per-exam marks for a single student in one subject — line chart data |
| `get_class_subject_trend(class_id, subject_id, school_id, limit)` | Per-exam class average/highest/lowest for a subject — trend chart data |
| `get_student_exam_marks(student_id, exam_id, school_id)` | All subject marks for one student in one exam; JOINs `Subject` for name |

### 3.3 Multi-Tenant Isolation Strategy

Repositories use **two isolation strategies**:

1. **Direct** (`school_id_field = "school_id"`): 15 of 27 repositories. The `BaseRepository` automatically injects `WHERE school_id = ?` into every query.
2. **Indirect** (`school_id_field = None`): 12 of 27 repositories (StreamSubject, ClassSubject, ClassPeriod, SyllabusCoverage, ExamClassMapping, Mark, GradeDefinition, ObjectiveExamQuestion, StudentObjectiveAnswer, ObjectiveExamResult, BaselineAssessmentScore, CoScholasticGrade). These are junction/child tables that inherit tenant scope through their parent's FK chain. Isolation relies on the **service layer** passing tenant-validated parent IDs.

### 3.4 Repository Issues

| # | Severity | Issue | Location |
|---|----------|-------|----------|
| R-1 | 🔴 Performance | `bulk_upsert_marks` iterates each mark in a **Python loop**, issuing individual SELECT + INSERT/UPDATE per row (**N+1 pattern**). For a class of 50 students × 10 subjects = 500 marks, this generates ~1 000 SQL statements. Should use `INSERT … ON CONFLICT … DO UPDATE`. | `MarkRepository.bulk_upsert_marks` |
| R-2 | 🟡 Design | `BaseRepository.bulk_update` also uses N+1: iterates `updates`, calls `self.update()` for each. Same performance concern for large batch sizes. | `BaseRepository.bulk_update` |
| R-3 | 🟡 Design | `compute_ranks` and `compute_class_ranks` use **raw SQL** (`text(...)` with `session.execute`). While parameterized (safe from injection), they bypass the ORM, making them harder to test with mocked sessions and fragile under schema changes. | `ObjectiveExamResultRepository`, `StudentReportCardRepository` |
| R-4 | 🟢 Minor | `set_default` (GradingScale, ReportCardTemplate) performs two queries: first unsets all defaults, then sets the new one. Should be a single `UPDATE … CASE` or use `RETURNING`. | `GradingScaleRepository`, `ReportCardTemplateRepository` |

---

## 4. Service Layer Analysis

### 4.1 Architecture

Each service class:
- Receives a repository instance via constructor injection.
- Receives a Pydantic schema (`Create`/`Update`) from the API layer.
- Calls `schema.model_dump()` to convert to dict, then delegates to the repository.
- Raises `ResourceNotFoundError` or `DuplicateResourceError` for business-rule violations.
- **Does not call `session.commit()`** — the session commit is handled externally (FastAPI dependency).

### 4.2 Service Inventory (26 classes)

| # | Service | Repository | Key Business Logic |
|---|---------|------------|-------------------|
| 1 | `StreamService` | `StreamRepository` | CRUD + duplicate name check |
| 2 | `SubjectService` | `SubjectRepository` | CRUD + duplicate code check + **`list_classes_for_subject`** *(new)* + **`bulk_create_subjects`** *(new)* |
| 3 | `StreamSubjectService` | `StreamSubjectRepository` + `StreamRepository` + `SubjectRepository` | Cross-entity validation: verifies stream & subject exist + same school |
| 4 | `ClassService` | `ClassRepository` + `StreamRepository` | Cross-entity validation + **`list_students_in_class`** *(new)* + **`get_class_summary`** *(new)* + **`bulk_create_classes`** *(new)* + **`assign_class_teacher`** *(new — validates teacher FK, updates `class_teacher_id`)* |
| 5 | `ClassSubjectService` | `ClassSubjectRepository` + `ClassRepository` + `SubjectRepository` | Cross-entity: verifies class & subject exist + same school |
| 6 | `ClassPeriodService` | `ClassPeriodRepository` + `ClassRepository` | Cross-entity + period overlap check |
| 7 | `CurriculumStructureService` | `CurriculumStructureRepository` + `SubjectRepository` | Validates subject exists |
| 8 | `TeachingPlanTemplateService` | `TeachingPlanTemplateRepository` + `SubjectRepository` | Validates subject exists |
| 9 | `TeachingPlanService` | `TeachingPlanRepository` + `ClassSubjectRepository` | Status validation (`VALID_STATUSES`), validates class_subject exists |
| 10 | `SyllabusCoverageService` | `SyllabusCoverageRepository` + `TeachingPlanRepository` | Status validation, validates plan exists |
| 11 | `ExamTypeService` | `ExamTypeRepository` | CRUD + duplicate name check |
| 12 | `ExamService` | `ExamRepository` + `ExamTypeRepository` + `ClassRepository` | Status validation, validates exam_type exists, validates class_ids + **`get_exams_kpi`** *(new)* |
| 13 | `ExamClassMappingService` | `ExamClassMappingRepository` + `ExamRepository` + `ClassRepository` + `SubjectRepository` | Triple cross-entity validation |
| 14 | `MarkService` | `MarkRepository` + `ExamClassMappingRepository` | `auto_assign_grade`, `bulk_entry` + **7 analytics methods** *(new — see §4.3)* |
| 15 | `GradingScaleService` | `GradingScaleRepository` | CRUD + `set_default` |
| 16 | `GradeDefinitionService` | `GradeDefinitionRepository` + `GradingScaleRepository` | Range overlap validation, validates scale exists |
| 17 | `QuestionBankService` | `QuestionBankRepository` + `SubjectRepository` | Validates subject exists, `bulk_create` |
| 18 | `ObjectiveExamService` | `ObjectiveExamRepository` + `ExamRepository` + `ClassRepository` + `SubjectRepository` | Triple cross-entity validation, status management |
| 19 | `StudentObjectiveAnswerService` | `StudentObjectiveAnswerRepository` + `ObjectiveExamQuestionRepository` | Auto-evaluates `is_correct` by comparing to question bank |
| 20 | `ObjectiveExamResultService` | `ObjectiveExamResultRepository` + `StudentObjectiveAnswerRepository` + `ObjectiveExamRepository` | `evaluate_student`: aggregates answers → result (correct, wrong, unattempted, percentage) |
| 21 | `BaselineAssessmentService` | `BaselineAssessmentRepository` + `ClassRepository` + `SubjectRepository` | Cross-entity validation, status management |
| 22 | `BaselineAssessmentScoreService` | `BaselineAssessmentScoreRepository` + `BaselineAssessmentRepository` | `bulk_create`, `proficiency_distribution` aggregation |
| 23 | `CoScholasticAreaService` | `CoScholasticAreaRepository` | CRUD + duplicate name check |
| 24 | `CoScholasticGradeService` | `CoScholasticGradeRepository` + `CoScholasticAreaRepository` | Validates area exists, `bulk_create` |
| 25 | `ReportCardTemplateService` | `ReportCardTemplateRepository` | CRUD + `set_default` |
| 26 | `StudentReportCardService` | `StudentReportCardRepository` + `ReportCardTemplateRepository` | `publish_batch`, `compute_ranks` (rank calculation via raw SQL) |

### 4.3 New Service Methods (TASK 3)

All new service methods follow the existing delegation pattern: validate existence/ownership, then delegate to the corresponding new repository method. No new service-level business logic beyond delegation was required for analytics methods.

| Service | New Method | Notes |
|---------|-----------|-------|
| `SubjectService` | `list_classes_for_subject(subject_id, school_id)` | Verifies subject exists, delegates to repo |
| `SubjectService` | `bulk_create_subjects(school_id, items)` | Delegates + service owns commit |
| `ClassService` | `list_students_in_class(class_id, school_id, limit, offset)` | Verifies class exists, delegates to repo |
| `ClassService` | `get_class_summary(class_id, school_id)` | Verifies class exists, delegates to repo |
| `ClassService` | `bulk_create_classes(school_id, items)` | Delegates + service owns commit |
| `ClassService` | `assign_class_teacher(class_id, school_id, teacher_id)` | Verifies class exists, updates `class_teacher_id`, commits |
| `ExamService` | `get_exams_kpi(school_id, academic_year_id)` | Delegates to `ExamRepository.get_exams_kpi` |
| `MarkService` | `get_marks_entry_status(exam_id, class_id, school_id)` | Delegates to repo |
| `MarkService` | `compute_class_ranklist(exam_id, class_id, school_id)` | Delegates to repo |
| `MarkService` | `get_marks_kpi(school_id, academic_year_id)` | Delegates to repo |
| `MarkService` | `get_class_exam_performance(class_id, school_id, subject_id, limit)` | Delegates to repo |
| `MarkService` | `get_student_subject_progression(student_id, subject_id, school_id, limit)` | Delegates to repo |
| `MarkService` | `get_class_subject_trend(class_id, subject_id, school_id, limit)` | Delegates to repo |
| `MarkService` | `get_student_exam_marks(student_id, exam_id, school_id)` | Delegates to repo |

### 4.3 Cross-Entity Validation Pattern

The service layer enforces referential integrity **in application code** for indirect-tenant repos. Example from `StreamSubjectService.create`:

```
1. Fetch stream by stream_id + school_id → 404 if missing
2. Fetch subject by subject_id + school_id → 404 if missing
3. Both exist and belong to same school → proceed to repo.create
```

This pattern is consistent across 14+ services, ensuring tenant isolation even when the repository itself has `school_id_field = None`.

### 4.4 Service Issues

| # | Severity | Issue | Location |
|---|----------|-------|----------|
| S-1 | 🔴 Critical | **No cross-service transactions.** Each service commits independently. A workflow like "create exam → map classes → enter marks" has no transactional guarantee. A failure mid-workflow leaves data in an inconsistent state. | All services |
| S-2 | 🔴 Critical | **No authorization checks within services.** Role enforcement (`admin`, `teacher`) exists only at the API layer. Any internal caller (workers, other services, tests) can bypass role checks entirely. | All services |
| S-3 | 🟡 Design | **No audit logging.** Mutations (create/update/delete) have no audit trail — who did what, when. Critical for a school ERP where regulatory compliance may require change tracking. | All services |
| S-4 | 🟡 Design | **No event emission.** No domain events (e.g., `ExamPublished`, `ReportCardGenerated`) are emitted. This makes it impossible to trigger side effects (notifications, re-indexing, analytics) without tight coupling. | All services |
| S-5 | 🟡 Gap | **No AI integration.** Despite the system being described as "AI-powered," the academic module has zero AI/ML hooks — no question generation, no grade prediction, no anomaly detection, no personalized learning paths. | All services |
| S-6 | 🟢 Minor | `MarkService.auto_assign_grade` fetches the grading scale on **every mark operation**. Should cache or batch. | `MarkService` |

---

## 5. API / Endpoint Coverage

### 5.1 Endpoint Map

The API is defined in `app/api/v1/academic.py` (3 287 lines). **All phases are now exposed.** The original 27 Phase-1 endpoints remain, and TASK 4 extended the file with endpoints for Phases 2–5 plus 15 new analytics/bulk endpoints.

#### Phase 1 — Academic Structure (original 27 + 7 new)

| Entity | Method | Path | Auth | Description |
|--------|--------|------|------|-------------|
| **Streams** | `POST` | `/streams` | admin | Create stream |
| | `GET` | `/streams` | admin, teacher | List streams |
| | `GET` | `/streams/{id}` | admin, teacher | Get stream |
| | `PATCH` | `/streams/{id}` | admin | Update stream |
| | `DELETE` | `/streams/{id}` | admin | Delete stream |
| **Subjects** | `POST` | `/subjects` | admin | Create subject |
| | **`POST`** | **`/subjects/bulk`** *(new)* | admin | Bulk create subjects (max 100) |
| | `GET` | `/subjects` | admin, teacher | List subjects |
| | `GET` | `/subjects/{id}` | admin, teacher | Get subject |
| | **`GET`** | **`/subjects/{id}/classes`** *(new)* | admin, teacher | List classes linked to a subject |
| | `PATCH` | `/subjects/{id}` | admin | Update subject |
| | `DELETE` | `/subjects/{id}` | admin | Delete subject |
| **Stream-Subjects** | `POST` | `/stream-subjects` | admin | Create mapping |
| | `GET` | `/stream-subjects` | admin, teacher | List by stream |
| | `DELETE` | `/stream-subjects/{id}` | admin | Delete mapping |
| **Classes** | `POST` | `/classes` | admin | Create class |
| | **`POST`** | **`/classes/bulk`** *(new)* | admin | Bulk create classes (max 50) |
| | `GET` | `/classes` | admin, teacher | List classes |
| | `GET` | `/classes/{id}` | admin, teacher | Get class |
| | **`GET`** | **`/classes/{id}/students`** *(new)* | admin, teacher | List enrolled students |
| | **`GET`** | **`/classes/{id}/summary`** *(new)* | admin, teacher | Aggregated class overview |
| | `PATCH` | `/classes/{id}` | admin | Update class |
| | `DELETE` | `/classes/{id}` | admin | Delete class |
| | **`PUT`** | **`/classes/{id}/teacher`** *(new)* | admin | Assign / change class teacher |
| **Class-Subjects** | `POST` | `/class-subjects` | admin | Create mapping |
| | `GET` | `/class-subjects` | admin, teacher | List by class |
| | `DELETE` | `/class-subjects/{id}` | admin | Delete mapping |
| | `PATCH` | `/class-subjects/{id}` | admin | Update mapping |
| **Class Periods** | `POST` | `/class-periods` | admin | Create period |
| | `GET` | `/class-periods` | admin, teacher | List periods |
| | `GET` | `/class-periods/{id}` | admin, teacher | Get period |
| | `PATCH` | `/class-periods/{id}` | admin | Update period |
| | `DELETE` | `/class-periods/{id}` | admin | Delete period |

#### Phase 2 — Curriculum & Teaching (new)

| Entity | Method | Path | Description |
|--------|--------|------|-------------|
| **Curriculum Structures** | `POST` | `/curricula` | Create curriculum |
| | `GET` | `/curricula` | List by subject/year |
| | `GET` | `/curricula/{id}` | Get curriculum |
| | `PATCH` | `/curricula/{id}` | Update curriculum |
| | `DELETE` | `/curricula/{id}` | Delete curriculum |
| **Teaching Plan Templates** | `POST` | `/teaching-plan-templates` | Create template |
| | `GET` | `/teaching-plan-templates` | List templates |
| | `GET` | `/teaching-plan-templates/{id}` | Get template |
| | `PATCH` | `/teaching-plan-templates/{id}` | Update template |
| | `DELETE` | `/teaching-plan-templates/{id}` | Delete template |
| **Teaching Plans** | `POST` | `/teaching-plans` | Create plan |
| | `GET` | `/teaching-plans` | List plans |
| | `GET` | `/teaching-plans/{id}` | Get plan |
| | `PATCH` | `/teaching-plans/{id}` | Update plan |
| | `DELETE` | `/teaching-plans/{id}` | Delete plan |
| **Syllabus Coverage** | `POST` | `/syllabus-coverage` | Create coverage entry |
| | `GET` | `/curricula/{id}/coverage` | List coverage by curriculum |
| | `GET` | `/classes/{id}/syllabus-coverage` | List coverage by class |
| | `GET` | `/syllabus-coverage/{id}` | Get coverage entry |
| | `PATCH` | `/syllabus-coverage/{id}` | Update coverage entry |
| | `DELETE` | `/syllabus-coverage/{id}` | Delete coverage entry |
| | `GET` | `/curricula/{id}/classes/{id}/coverage-summary` | Coverage % summary |

#### Phase 3 — Exams, Marks, & Grading (new)

| Entity | Method | Path | Description |
|--------|--------|------|-------------|
| **Exam Types** | `POST/GET/GET/PATCH/DELETE` | `/exam-types[/{id}]` | Full CRUD |
| **Exams** | `POST` | `/exams` | Create exam |
| | **`GET`** | **`/exams/kpi`** *(new)* | KPI dashboard (draft/published/completed counts, avg pass rate) |
| | `GET` | `/exams` | List exams |
| | `GET` | `/exams/{id}` | Get exam |
| | `PATCH` | `/exams/{id}` | Update exam |
| | `DELETE` | `/exams/{id}` | Delete exam |
| **Exam-Class Mappings** | `POST/GET/GET/PATCH/DELETE` | `/exam-class-mappings[/{id}]` | Full CRUD |
| **Marks** | `POST` | `/marks` | Create mark |
| | `POST` | `/marks/bulk` | Bulk upsert marks |
| | **`GET`** | **`/marks/kpi`** *(new)* | KPI dashboard (total entries, school avg, pass rate, subjects below threshold) |
| | `GET` | `/marks` | List marks |
| | `GET` | `/marks/{id}` | Get mark |
| | `PATCH` | `/marks/{id}` | Update mark |
| | `DELETE` | `/marks/{id}` | Delete mark |
| | **`GET`** | **`/exams/{exam_id}/classes/{class_id}/marks-status`** *(new)* | Marks entry completion status |
| | **`GET`** | **`/exams/{exam_id}/classes/{class_id}/ranklist`** *(new)* | Dense-ranked student ranklist |
| | **`GET`** | **`/marks/classes/{class_id}/performance`** *(new)* | Per-exam avg marks bar chart |
| | **`GET`** | **`/marks/students/{student_id}/subjects/{subject_id}/progression`** *(new)* | Student's exam-over-exam progression |
| | **`GET`** | **`/marks/classes/{class_id}/subjects/{subject_id}/trend`** *(new)* | Class avg/high/low trend for a subject |
| | **`GET`** | **`/marks/students/{student_id}/exams/{exam_id}`** *(new)* | All subject marks for a student in one exam |
| **Grading Scales** | `POST/GET/GET/PATCH/DELETE` + `PUT /{id}/default` | Full CRUD + set-default |
| **Grade Definitions** | `POST/GET/GET/PATCH/DELETE` | Full CRUD |

#### Phases 4 & 5 (new)

Full CRUD endpoints for: `QuestionBank`, `ObjectiveExam`, `ObjectiveExamQuestion`, `StudentObjectiveAnswer`, `ObjectiveExamResult`, `BaselineAssessment`, `BaselineAssessmentScore`, `CoScholasticArea`, `CoScholasticGrade`, `ReportCardTemplate`, `StudentReportCard` — including bulk-entry, publish-batch, and rank-computation endpoints.

**Total endpoints: 60+** (was 27; +33 net, of which 15 are new analytics/bulk endpoints added by TASK 4).

### 5.2 API Patterns

- **Authentication**: All endpoints require a valid JWT token via `Depends(get_current_user)`.
- **Authorization**: Write operations (POST/PUT/DELETE) require `admin` role. Read operations allow `admin` or `teacher`.
- **Tenant isolation**: `school_id` is extracted from the JWT — never accepted from the client.
- **Pagination**: `limit` (default 50) and `offset` (default 0) query parameters.
- **Error handling**: Services raise `ResourceNotFoundError` (→ 404) or `DuplicateResourceError` (→ 409), caught by FastAPI exception handlers.

### 5.3 Remaining API Gaps

| # | Severity | Issue |
|---|----------|-------|
| A-2 | 🟡 Design | No **filtering/search** query parameters on most list endpoints. Only `limit`/`offset` pagination. |
| A-3 | 🟡 Gap | No student-role or parent-role access to their own data. |
| A-4 | 🟢 Minor | `StreamSubject` list endpoint hardcodes `stream_id` as a required query parameter. |
| A-5 | 🟢 Minor | No OpenAPI tags or sub-grouping by entity — all 60+ endpoints share one router prefix. |

> **Note:** Issues A-1 (no API for Phases 2–5) and A-4 (no bulk endpoints exposed) from the original audit have been **resolved** by TASK 4.

---

## 6. Test Coverage Analysis

### 6.1 Test Infrastructure

- **Framework**: `pytest` + `pytest-asyncio`
- **Database**: Real PostgreSQL (Supabase) with **savepoint-based rollback** — each test runs inside a nested transaction that is rolled back, ensuring full isolation without teardown lag.
- **Fixtures**: `conftest.py` (915 lines) provides school/academic_year fixtures, stub tables for `teachers` and `students` (FK targets), and factory fixtures for Phase 1–5 entities.
- **Total test code**: ~7 800 lines.

### 6.2 Test Class Inventory

#### Repository Tests (27 test classes + 1 cross-cutting)

| # | Test Class | Lines | Coverage Focus |
|---|-----------|-------|----------------|
| 1 | `TestStreamRepository` | ~225 | CRUD, tenant isolation (4 isolation tests), duplicate detection |
| 2 | `TestSubjectRepository` | ~185 | CRUD, `list_by_type`, tenant isolation |
| 3 | `TestStreamSubjectRepository` | ~118 | CRUD, `list_by_stream`, `list_by_subject` |
| 4 | `TestClassRepository` | ~184 | CRUD, `list_by_stream/year/grade_level`, tenant isolation |
| 5 | `TestClassSubjectRepository` | ~148 | CRUD, `list_by_class/subject/teacher` |
| 6 | `TestClassPeriodRepository` | ~175 | CRUD, overlap detection, `list_by_day` |
| 7 | `TestCurriculumStructureRepository` | ~175 | CRUD, `list_by_subject/year` |
| 8 | `TestTeachingPlanTemplateRepository` | ~73 | CRUD, `list_by_subject/grade` |
| 9 | `TestTeachingPlanRepository` | ~147 | CRUD, `list_by_teacher/status` |
| 10 | `TestSyllabusCoverageRepository` | ~147 | CRUD, `list_by_plan/status` |
| 11 | `TestExamTypeRepository` | ~81 | CRUD, `list_active` |
| 12 | `TestExamRepository` | ~136 | CRUD, `list_by_type/year/status` |
| 13 | `TestExamClassMappingRepository` | ~116 | CRUD, `list_by_exam/class` |
| 14 | `TestMarkRepository` | ~129 | CRUD, `list_by_mapping/student`, `compute_subject_statistics` |
| 15 | `TestGradingScaleRepository` | ~69 | CRUD, `set_default` |
| 16 | `TestGradeDefinitionRepository` | ~73 | CRUD, `list_by_scale`, `get_for_percentage` |
| 17 | `TestQuestionBankRepository` | ~85 | CRUD, `list_by_subject/difficulty/type`, `search_questions` |
| 18 | `TestObjectiveExamRepository` | ~72 | CRUD, `list_by_exam/class/status` |
| 19 | `TestObjectiveExamQuestionRepository` | ~129 | CRUD, `bulk_create`, `count_by_exam` |
| 20 | `TestObjectiveExamResultRepository` | ~101 | CRUD, `list_by_exam/student`, `compute_ranks` |
| 21 | `TestBaselineAssessmentRepository` | ~95 | CRUD, `list_by_class/subject/year/status` |
| 22 | `TestBaselineAssessmentScoreRepository` | ~225 | CRUD, `proficiency_distribution`, `bulk_create_scores` |
| 23 | `TestCoScholasticAreaRepository` | ~103 | CRUD, `list_by_category` |
| 24 | `TestCoScholasticGradeRepository` | ~207 | CRUD, `list_by_student/area/class_year`, `bulk_create_grades` |
| 25 | `TestReportCardTemplateRepository` | ~82 | CRUD, `set_default`, `list_by_year` |
| 26 | `TestStudentReportCardRepository` | ~168 | CRUD, `publish_batch`, `compute_class_ranks` |
| 27 | `TestCrossCuttingTenantIsolation` | ~305 | Multi-entity cross-tenant access prevention |

#### Service Tests (28 test classes)

| # | Test Class | Lines | Coverage Focus |
|---|-----------|-------|----------------|
| 1 | `TestStreamService` | ~117 | CRUD, not-found, duplicate, empty update |
| 2 | `TestSubjectService` | ~38 | Basic CRUD |
| 3 | `TestStreamSubjectService` | ~143 | Cross-entity validation, cross-school rejection |
| 4 | `TestClassService` | ~94 | Cross-entity validation, not-found |
| 5 | `TestClassSubjectService` | ~165 | Cross-entity, cross-school rejection |
| 6 | `TestClassPeriodService` | ~76 | Period validation |
| 7 | `TestTransactionSafety` | ~35 | Verifies flush-not-commit discipline |
| 8 | `TestCurriculumStructureService` | ~134 | Cross-entity validation |
| 9 | `TestTeachingPlanTemplateService` | ~73 | Cross-entity validation |
| 10 | `TestTeachingPlanService` | ~159 | Status validation, cross-entity |
| 11 | `TestSyllabusCoverageService` | ~232 | Status validation, cross-entity |
| 12 | `TestExamTypeService` | ~59 | CRUD, duplicate |
| 13 | `TestExamService` | ~152 | Status validation, cross-entity |
| 14 | `TestExamClassMappingService` | ~96 | Triple cross-entity validation |
| 15 | `TestMarkService` | ~155 | auto_assign_grade, bulk_entry |
| 16 | `TestGradingScaleService` | ~59 | CRUD, set_default |
| 17 | `TestGradeDefinitionService` | ~81 | Range overlap, cross-entity |
| 18 | `TestQuestionBankService` | ~145 | Cross-entity, bulk_create |
| 19 | `TestObjectiveExamService` | ~144 | Cross-entity, status |
| 20 | `TestStudentObjectiveAnswerService` | ~65 | Auto-evaluate is_correct |
| 21 | `TestObjectiveExamResultService` | ~81 | evaluate_student aggregation |
| 22 | `TestBaselineAssessmentService` | ~91 | Cross-entity, status |
| 23 | `TestBaselineAssessmentScoreService` | ~132 | bulk_create, proficiency_distribution |
| 24 | `TestCoScholasticAreaService` | ~113 | CRUD, duplicate |
| 25 | `TestCoScholasticGradeService` | ~61 | Cross-entity, bulk_create |
| 26 | `TestReportCardTemplateService` | ~84 | CRUD, set_default |
| 27 | `TestStudentReportCardService` | ~150 | publish_batch, compute_ranks |
| 28 | `TestExtendedTransactionSafety` | ~81 | Extended flush discipline checks |

### 6.3 Test Strengths

- ✅ **Full entity coverage** — every model/repo/service has a dedicated test class.
- ✅ **Tenant isolation explicitly tested** — `TestCrossCuttingTenantIsolation` + per-entity isolation tests verify school_a cannot access school_b data.
- ✅ **Transaction safety tested** — dedicated `TestTransactionSafety` and `TestExtendedTransactionSafety` classes verify flush-not-commit discipline.
- ✅ **Real database** — tests run against PostgreSQL with savepoint rollback; no mocking of DB layer.
- ✅ **Negative path coverage** — not-found, duplicate, invalid-status scenarios tested.

### 6.4 Test Gaps

| # | Severity | Gap |
|---|----------|-----|
| T-1 | 🔴 Critical | **No API/endpoint tests.** Zero tests for `app/api/v1/academic.py`. Auth, role checks, HTTP status codes, and error response formats are untested. | 
| T-2 | 🟡 Design | **No concurrency tests.** No tests for race conditions (e.g., two users setting default grading scale simultaneously, concurrent mark entry). |
| T-3 | 🟡 Design | **No edge-case data tests.** No tests for boundary values (max marks = 0, empty JSONB, unicode names, extremely long strings, negative values). |
| T-4 | 🟡 Design | **No bulk operation stress tests.** `bulk_upsert_marks` and `bulk_create_scores` are tested with small sets (2–5 items) but not at realistic scale (500+). |
| T-5 | 🟢 Minor | **Schema validation not tested.** Pydantic schemas (267 lines of imports) have no dedicated test file. |

---

## 7. Feature Coverage Checklist

### Legend
- ✅ = Fully implemented (model + repo + service + API + tests)
- ⚙️ = Backend-ready (model + repo + service + tests, **no API**)
- 🔧 = Partially built
- ❌ = Not implemented

### Phase 1 — Academic Structure

| Feature | Status | Notes |
|---------|--------|-------|
| Stream CRUD | ✅ | Complete |
| Subject CRUD (incl. language_level) | ✅ | Complete |
| Subject bulk create | ✅ | API + service + repo added (TASK 2–4) |
| Subject → classes lookup | ✅ | API + service + repo added (TASK 2–4) |
| Stream-Subject mapping | ✅ | Complete |
| Class CRUD (with stream, year, section) | ✅ | Complete |
| Class bulk create | ✅ | API + service + repo added (TASK 2–4) |
| Class students list | ✅ | API + service + repo added (TASK 2–4) |
| Class summary (counts + teacher) | ✅ | API + service + repo added (TASK 2–4) |
| Assign class teacher | ✅ | API + service added (TASK 3–4) |
| Class-Subject mapping (with teacher assignment) | ✅ | Complete |
| Class Period scheduling (with overlap detection) | ✅ | Complete |

### Phase 2 — Curriculum & Teaching

| Feature | Status | Notes |
|---------|--------|-------|
| Curriculum structure definition (JSONB units) | ✅ | API added (TASK 4) |
| Teaching plan templates | ✅ | API added (TASK 4) |
| Teaching plan CRUD (with status workflow) | ✅ | API added (TASK 4) |
| Syllabus coverage tracking | ✅ | API added (TASK 4) |

### Phase 3 — Exams, Marks, Grading

| Feature | Status | Notes |
|---------|--------|-------|
| Exam type management | ✅ | API added (TASK 4) |
| Exam CRUD (with status workflow) | ✅ | API added (TASK 4) |
| Exam KPI dashboard | ✅ | New repo + service + API (TASK 2–4) |
| Exam-class-subject mapping | ✅ | API added (TASK 4) |
| Mark entry (individual) | ✅ | API added (TASK 4) |
| Mark entry (bulk upsert) | ✅ | API added (TASK 4); N+1 performance issue still open |
| Auto-grade assignment | ✅ | API added (TASK 4) |
| Marks KPI dashboard | ✅ | New repo + service + API (TASK 2–4) |
| Marks entry status (completion %) | ✅ | New repo + service + API (TASK 2–4) |
| Class ranklist (dense rank) | ✅ | New repo + service + API (TASK 2–4) |
| Class exam performance (bar chart) | ✅ | New repo + service + API (TASK 2–4) |
| Student subject progression (line chart) | ✅ | New repo + service + API (TASK 2–4) |
| Class subject trend (avg/high/low) | ✅ | New repo + service + API (TASK 2–4) |
| Student exam marks (all subjects) | ✅ | New repo + service + API (TASK 2–4) |
| Subject statistics (avg, min, max, pass%) | ✅ | API added (TASK 4) |
| Grading scale management | ✅ | API added (TASK 4) |
| Grade definition (range-based) | ✅ | API added (TASK 4) |

### Phase 4 — Objective Exams

| Feature | Status | Notes |
|---------|--------|-------|
| Question bank management | ✅ | API added (TASK 4) |
| Objective exam creation | ✅ | API added (TASK 4) |
| Question linking with ordering | ✅ | API added (TASK 4) |
| Student answer submission (auto-evaluation) | ✅ | API added (TASK 4); partitioned table, no FK constraints |
| Result computation (aggregate scoring) | ✅ | API added (TASK 4) |
| Rank computation | ✅ | API added (TASK 4); raw SQL still in use |

### Phase 5 — Assessments & Report Cards

| Feature | Status | Notes |
|---------|--------|-------|
| Baseline assessment management | ✅ | API added (TASK 4) |
| Baseline score entry (bulk) | ✅ | API added (TASK 4) |
| Proficiency distribution analytics | ✅ | API added (TASK 4) |
| Co-scholastic area management | ✅ | API added (TASK 4) |
| Co-scholastic grade entry (bulk) | ✅ | API added (TASK 4) |
| Report card template management | ✅ | API added (TASK 4) |
| Student report card generation | ✅ | API added (TASK 4) |
| Batch publishing | ✅ | API added (TASK 4) |
| Class rank computation | ✅ | API added (TASK 4); raw SQL still in use |

### Features Not Implemented

| Feature | Status | Priority |
|---------|--------|----------|
| Student CRUD / enrollment | ❌ | Likely in a separate module |
| Attendance tracking | ❌ | Not in academic module |
| Timetable auto-generation | ❌ | Periods exist, no generation |
| Promotion / year-end rollover | ❌ | High need |
| Parent/student portal access | ❌ | Only admin/teacher roles |
| Notification on exam/result publish | ❌ | No event system |
| AI-powered analytics / recommendations | ❌ | Claimed but not built |
| Grade/mark export (PDF/Excel) | ❌ | No export functionality |
| Academic calendar management | ❌ | Not modeled |
| Fee-academic integration | ❌ | No cross-module hooks |

---

## 8. Architecture Risk Assessment

### 8.1 Structural Risks

| # | Risk | Severity | Description | Recommendation | Status |
|---|------|----------|-------------|----------------|--------|
| AR-1 | **Monolithic files** | 🟡 Medium | `repositories.py` (4 228 lines) and `services.py` (3 775 lines) each contain all classes in a single file. This harms readability, git merge workflows, and IDE performance. | Split into per-entity or per-phase files. | Open |
| AR-2 | **Empty module API** | � Low | `modules/academic/api.py` is still 0 bytes. Routes live in `app/api/v1/academic.py` outside the module boundary. | Move routes into the module. | Open |
| AR-3 | **Duplicate relationship** | ~~🔴 High~~ ✅ **Resolved** | `ClassSubject.class_` was defined twice. The duplicate has been removed (TASK 0). | — | **Resolved** |
| AR-4 | **No dependency injection container** | 🟡 Medium | Services manually instantiate repositories in the API layer. | Consider FastAPI `Depends()` chain or a lightweight DI container. | Open |
| AR-5 | **Raw SQL for ranking** | 🟡 Medium | `compute_ranks` and `compute_class_ranks` use `text(...)`. Should use `func.rank().over()` ORM window functions. | Refactor to ORM window functions. | Open |

### 8.2 Scalability Risks

| # | Risk | Severity | Description |
|---|------|----------|-------------|
| SC-1 | **N+1 in bulk_upsert_marks** | 🔴 High | 500 marks → ~1 000 SQL queries. This will timeout for large classes. |
| SC-2 | **No connection pooling tuning** | 🟡 Medium | No evidence of explicit pool sizing, overflow, or timeout configuration for async sessions. Supabase has connection limits. |
| SC-3 | **No caching layer** | 🟡 Medium | Frequently-read data (grading scales, exam types, class lists) is fetched from DB on every request. No Redis/in-memory cache. |
| SC-4 | **JSONB growth** | 🟢 Low | `report_data` JSONB on `student_report_cards` could grow large (all subjects, marks, grades for a year). No size limits or archival strategy. |

### 8.3 Maintainability Risks

| # | Risk | Severity | Description |
|---|------|----------|-------------|
| MA-1 | **Cross-entity validation in services** | 🟡 Medium | Every junction-entity service manually validates parent existence and tenant ownership. This is repetitive (~14 services) and could be generalized into a mixin or decorator. |
| MA-2 | **Status constants as string sets** | 🟢 Low | `VALID_STATUSES = {"draft", "active", "completed"}` scattered across services. Should be Enums on the model. |
| MA-3 | **No migration version tracking** | 🟢 Low | Models define CHECK constraints and unique constraints in code, but there's no systematic validation that these match what Alembic has actually applied. |

---

## 9. Security & Multi-Tenant Audit

### 9.1 Tenant Isolation — Assessment

| Layer | Mechanism | Effectiveness |
|-------|-----------|---------------|
| **API** | `school_id` extracted from JWT `get_current_user` — never from request body/query | ✅ Strong |
| **Service** | Cross-entity validation ensures parent entity belongs to same `school_id` | ✅ Strong |
| **Repository (Direct)** | 15 repos filter by `school_id` in every query via `BaseRepository._apply_school_filter` | ✅ Strong |
| **Repository (Indirect)** | 12 repos have `school_id_field = None`; rely on FK chain through parent | ⚠️ Medium — correct today, but a new query method could forget to join through the parent |
| **Database** | No Row-Level Security (RLS) policies on tenant-scoped tables | ⚠️ Defense-in-depth gap |

### 9.2 Authentication & Authorization

| Check | Status | Notes |
|-------|--------|-------|
| JWT required on all endpoints | ✅ | Via `Depends(get_current_user)` |
| Role-based access (admin/teacher) | ✅ | `require_role()` dependency on all routes |
| Student role access | ❌ | No student-facing endpoints |
| API key / service-to-service auth | ❌ | Not implemented |
| Rate limiting per tenant | ❌ | Module-level rate limiting absent (middleware exists globally) |
| Input validation (Pydantic) | ✅ | All inputs go through schema validation |

### 9.3 Data Security

| Check | Status | Notes |
|-------|--------|-------|
| SQL injection prevention | ✅ | ORM parameterization + parameterized raw SQL |
| JSONB injection prevention | ⚠️ | JSONB fields accept arbitrary structures — no schema validation |
| PII handling (student names, IDs) | ⚠️ | No encryption at rest for student-linked data |
| Mass assignment protection | ✅ | `model_dump(exclude_unset=True)` on updates |
| Cascading deletes | ⚠️ | Hard deletes with no FK ON DELETE CASCADE in most relationships — orphan records possible |

### 9.4 Security Issues

| # | Severity | Issue |
|---|----------|-------|
| SEC-1 | 🟡 Medium | **No RLS on PostgreSQL.** Supabase supports RLS natively. Adding RLS as defense-in-depth would prevent data leaks from a rogue query or direct DB access. |
| SEC-2 | 🟡 Medium | **JSONB fields unvalidated.** `template_config`, `report_data`, `options`, `weekly_plan` accept arbitrary JSON. A malicious or buggy client could inject oversized or malformed data. |
| SEC-3 | 🟡 Medium | **Hard-delete without cascade.** Deleting a `Stream` does not cascade to `stream_subjects` or `classes`. Orphaned records may cause FK violations or stale data. |
| SEC-4 | 🟢 Low | **No field-level permissions.** A `teacher` role can see all fields on all accessible entities. No field masking for sensitive data. |

---

## 10. Missing Capabilities

### 10.1 Critical Missing (blocks production use)

| Capability | Impact | Estimated Effort | Status |
|-----------|--------|-----------------|--------|
| **API endpoints for Phases 2–5** | 82% of the module inaccessible over HTTP | Medium | ✅ **Resolved (TASK 4)** |
| **API tests** | Zero confidence in HTTP layer correctness | Medium | Open |
| **Cascade delete or soft-delete** | Orphaned records / data loss risk | Medium | Open |
| **Transaction orchestration** | Multi-step workflows lack atomicity | High | Open |

### 10.2 Important Missing (limits operational readiness)

| Capability | Impact | Status |
|-----------|--------|--------|
| **Audit logging** | Regulatory non-compliance; no change history | Open |
| **Event system** | No notifications, no async processing hooks | Open |
| **Bulk endpoint exposure** | Mark entry, answer submission, grade entry | ✅ **Resolved (TASK 4)** — bulk endpoints now exposed |
| **Search / filtering on list endpoints** | Users must paginate through all records | Open |
| **PATCH partial updates** | Clients forced to send full objects | ✅ **Resolved** — all Phase 2–5 updates use PATCH |
| **Export (PDF/Excel)** | Report cards, marksheets cannot be exported | Open |
| **Student / parent role access** | Students and parents cannot view their own data | Open |

### 10.3 Nice-to-Have (enhances product quality)

| Capability | Impact |
|-----------|--------|
| **AI-powered question generation** | Claimed but not built |
| **Predictive analytics** | Grade prediction, at-risk student identification |
| **Academic calendar integration** | Exam scheduling, holiday awareness |
| **Timetable auto-generation** | Period data exists but no scheduling algorithm |
| **Cross-module integration** | Fee defaulters blocked from exams, transport linked to classes |
| **Versioned report cards** | No history of previously generated reports |
| **Redis caching** | Grading scales, exam types, templates — frequently read, rarely changed |

---

## 11. Overall Scores & Top Improvements

### 11.1 Module Scores

| Dimension | Score (Original) | Score (Updated) | Justification |
|-----------|-----------------|-----------------|---------------|
| **Data Model Completeness** | 8.0 / 10 | **8.5 / 10** | Duplicate relationship bug (M-1) fixed. All other model issues remain. |
| **Repository Layer Quality** | 7.5 / 10 | **8.0 / 10** | 11 new well-structured analytics methods added. Redundant local imports cleaned up. N+1 in `bulk_upsert_marks` still open. |
| **Service Layer Quality** | 7.0 / 10 | **7.5 / 10** | 11 new delegation methods added cleanly. No transactions, no audit, no events still apply. |
| **API Coverage** | 3.0 / 10 | **7.5 / 10** | All 5 phases now have endpoints. 15 new analytics/bulk endpoints added. Still missing: search/filter params, student/parent roles, export. |
| **Test Coverage** | 7.0 / 10 | **7.0 / 10** | No new tests written for the new methods/endpoints. Zero API tests remains the biggest gap. |
| **Security & Multi-Tenancy** | 7.5 / 10 | **7.5 / 10** | No change. New endpoints follow same JWT + `school_id` pattern. |
| **Architecture & Maintainability** | 5.5 / 10 | **6.0 / 10** | AR-3 (duplicate relationship) resolved. Files are now larger (4 228 / 3 775 lines). Split into per-entity files still needed. |
| **Production Readiness** | 4.0 / 10 | **6.5 / 10** | All phases now accessible via HTTP. Analytics KPIs available. Remaining blockers: no API tests, no audit trail, no cascade protection. |

### 11.2 Overall Module Score: ~~6.2~~ **7.3 / 10**

The critical API coverage gap has been resolved. All 5 phases are now exposed via HTTP, and the module includes 15 new analytics/bulk endpoints covering KPI dashboards, ranklists, performance charts, and progression tracking. The primary remaining gaps are test coverage of the API layer and transaction safety.

### 11.3 Top Improvements (Updated Priority Order)

| # | Improvement | Impact | Effort | Status |
|---|-------------|--------|--------|--------|
| 1 | **Implement API endpoints for Phases 2–5** | Unblocks 82% of module functionality | Medium | ✅ **Done** |
| 2 | **Write API/endpoint tests** (auth, roles, HTTP codes, error formats) | Confidence in the HTTP contract | Medium | Open |
| 3 | **Fix `ClassSubject` duplicate relationship** | Eliminates undefined ORM behavior | Trivial | ✅ **Done** |
| 4 | **Replace `bulk_upsert_marks` N+1 with `INSERT … ON CONFLICT`** | 100x performance improvement for mark entry | Low | Open |
| 5 | **Add `SoftDeleteMixin` to all models** + cascade rules | Prevents data loss, enables audit | Medium | Open |
| 6 | **Introduce transaction orchestration** (Unit of Work) for multi-entity workflows | Ensures data consistency | High | Open |
| 7 | **Split `repositories.py` and `services.py`** into per-entity files | Maintainability, merge conflicts, IDE performance | Low | Open |
| 8 | **Add audit logging** (who changed what, when) | Regulatory compliance | Medium | Open |
| 9 | **Add search/filter query parameters** to list endpoints | Usability | Low | Open |
| 10 | **Add PostgreSQL RLS policies** for defense-in-depth tenant isolation | Security hardening | Medium | Open |

---

*End of Audit Report*
