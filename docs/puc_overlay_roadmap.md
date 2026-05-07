# PUC Overlay Architecture — Detailed Roadmap

**Acadion AI — Karnataka PUC (11th & 12th) Extension**
**Date:** May 2026 | **Status:** Architectural Specification (Pre-Implementation)

---

## 1. System Architecture Comparison

### 1.1 Current Model (K–10/SSLC)

| Dimension | Current Behavior |
|---|---|
| **Academic unit** | `class` (grade + section). All students in a class share the same subject set. |
| **Subject assignment** | `class_subjects` table — subjects belong to a class, optionally filtered by `stream_id`. |
| **Attendance** | `student_attendance` — one row per student per date. Class-level daily attendance. No subject dimension. |
| **Exams** | `exams` → `exam_class_mapping` → `marks`. One exam cycle per term. Single-attempt. |
| **Timetable** | `timetable` table + CP-SAT solver. Class-period-subject-teacher grid. Deeply coupled to `classes`, `class_subjects`, `teachers`. |
| **Fee structure** | `class_fee_structure` / `class_fee_assignments` — fee tied to class. |
| **Report cards** | `student_report_cards` — aggregated per exam per class. |

### 1.2 PUC Model (Required)

| Dimension | PUC Requirement |
|---|---|
| **Academic unit** | `combination` (PCMB, PCMC, CEBA, etc.). Students in the same section can have different subject sets. |
| **Subject assignment** | Per-student via combination. 6 subjects: 2 languages (Part I) + 4 optionals (Part II). |
| **Attendance** | Per-subject, per-session. 75% per subject required for board exam eligibility. Theory/practical tracked separately. |
| **Exams** | Board exams with 3 attempts/year (Exam 1/2/3). Best-of logic. 20-mark internal assessment. Practical records. |
| **Timetable** | Cross-section offerings. Language groups and lab batches mix students. NOT class-centric. |
| **Fee structure** | Combination-specific (Science higher than Commerce due to labs). |
| **Report cards** | Best-attempt aggregation. Practical bonus from attendance. 30%/33% passing rules. |

### 1.3 Fundamental Incompatibility

The timetable solver operates on the invariant: **one class = one fixed set of subjects = one schedule grid**. PUC breaks this invariant because students within the same section have different subjects. The solver's `class_subjects` input, `subject_teacher_map` parsing (from `SUBJECT:TEACHER;...` CSV format), and section-level constraint modeling all assume homogeneous subject sets per section.

**Conclusion:** PUC requires a parallel academic layer. The existing class-centric path remains untouched for K–10.

---

## 2. PUC Overlay Architecture

### 2.1 Coexistence Strategy

```
┌─────────────────────────────────────────────────┐
│                   schools table                  │
│  configuration->>'institution_type':             │
│    'school' | 'puc_college' | 'hybrid'           │
└────────────────────┬────────────────────────────┘
                     │
         ┌───────────┴───────────┐
         │                       │
    ┌────▼────┐           ┌──────▼──────┐
    │ K–10    │           │ PUC Overlay │
    │ Module  │           │ Module      │
    │         │           │             │
    │ classes │           │ puc_*       │
    │ class_  │           │ tables      │
    │ subjects│           │             │
    │ student_│           │ puc_student_│
    │ attend. │           │ subjects    │
    │ timetable│          │ subject_    │
    │ (solver) │          │ attendance  │
    │ marks   │           │ board_exam_ │
    │ report_ │           │ attempts    │
    │ cards   │           │ internal_   │
    └─────────┘           │ assessments │
                          └─────────────┘
```

**Key principle:** PUC module is a new vertical slice under `modules/puc/` following the exact same structure (models, schemas, repositories, services, api). It imports from `core/`, `db/`, `infrastructure/` — never from `modules/academic/` internals.

### 2.2 Mode Detection

Add a field to `schools.configuration` JSONB:

```json
{
  "institution_type": "puc_college",
  "puc_config": {
    "board": "KSEAB",
    "academic_year_format": "PUC",
    "attendance_mode": "subject_wise",
    "practical_bonus_enabled": true
  }
}
```

Service-level branching:

```python
def is_puc_school(school_config: dict) -> bool:
    return school_config.get("institution_type") in ("puc_college", "hybrid")
```

The `require_module('puc')` dependency guard (same pattern as existing modules) ensures PUC endpoints are only accessible when the PUC module is enabled for the school.

### 2.3 Shared vs Isolated Entities

| Entity | Shared or PUC-Only | Notes |
|---|---|---|
| `schools` | Shared | `institution_type` flag in `configuration` |
| `academic_years` | Shared | Same table, same lifecycle |
| `profiles`, `user_roles` | Shared | Users are users |
| `teachers`, `teacher_subjects` | Shared | Same teachers teach PUC |
| `subjects` | Shared | PUC subjects are rows in existing `subjects` table (with `category` for classification) |
| `classes` | Shared | PUC sections are still rows in `classes` (grade_level 11/12). The solver ignores them via grade_band filter. |
| `streams` | Shared | Existing `streams` table already has Science/Commerce/Arts |
| `puc_combinations` | **PUC-Only** | New table |
| `puc_combination_subjects` | **PUC-Only** | New table |
| `puc_student_subjects` | **PUC-Only** | New table |
| `puc_subject_attendance` | **PUC-Only** | New table (partitioned) |
| `puc_instructional_sessions` | **PUC-Only** | New table |
| `puc_internal_assessments` | **PUC-Only** | New table |
| `puc_practical_records` | **PUC-Only** | New table |
| `puc_board_exam_attempts` | **PUC-Only** | New table |
| `student_attendance` | Shared | K–10 continues using this unchanged |
| `timetable` | Shared (K–10 only) | PUC does NOT use this table for scheduling |
| `timetable_*` solver tables | Untouched | No PUC interaction |

---

## 3. Data Model Plan

### 3.1 New Tables

#### `puc_combinations`

```sql
CREATE TABLE puc_combinations (
    id          SERIAL PRIMARY KEY,
    school_id   INTEGER NOT NULL REFERENCES schools(school_id),
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id),
    stream_id   INTEGER NOT NULL REFERENCES streams(id),
    code        VARCHAR(10) NOT NULL,       -- 'PCMB', 'CEBA', etc.
    name        VARCHAR(100) NOT NULL,      -- 'Physics Chemistry Math Biology'
    is_sanctioned BOOLEAN DEFAULT TRUE,     -- approved by PUE board
    max_students INTEGER,
    is_active   BOOLEAN DEFAULT TRUE,
    created_at  TIMESTAMPTZ DEFAULT NOW(),
    updated_at  TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (school_id, academic_year_id, code)
);

CREATE INDEX idx_puc_comb_school_year ON puc_combinations(school_id, academic_year_id);
```

#### `puc_combination_subjects`

```sql
CREATE TABLE puc_combination_subjects (
    id              SERIAL PRIMARY KEY,
    combination_id  INTEGER NOT NULL REFERENCES puc_combinations(id) ON DELETE CASCADE,
    subject_id      INTEGER NOT NULL REFERENCES subjects(subject_id),
    part            VARCHAR(10) NOT NULL CHECK (part IN ('part_i', 'part_ii')),
    subject_role    VARCHAR(20) NOT NULL CHECK (subject_role IN (
        'language_1', 'language_2',
        'optional_1', 'optional_2', 'optional_3', 'optional_4'
    )),
    has_practical   BOOLEAN DEFAULT FALSE,
    theory_max_marks    NUMERIC DEFAULT 70,
    practical_max_marks NUMERIC DEFAULT 30,
    ia_max_marks        NUMERIC DEFAULT 20,
    periods_per_week    INTEGER DEFAULT 5,
    UNIQUE (combination_id, subject_role)
);
```

#### `puc_student_subjects`

```sql
CREATE TABLE puc_student_subjects (
    id              BIGSERIAL PRIMARY KEY,
    school_id       INTEGER NOT NULL REFERENCES schools(school_id),
    student_id      INTEGER NOT NULL REFERENCES students(student_id),
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id),
    combination_id  INTEGER NOT NULL REFERENCES puc_combinations(id),
    subject_id      INTEGER NOT NULL REFERENCES subjects(subject_id),
    subject_role    VARCHAR(20) NOT NULL,
    is_active       BOOLEAN DEFAULT TRUE,
    enrolled_at     TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (school_id, student_id, academic_year_id, subject_id)
);

CREATE INDEX idx_puc_ss_student_year ON puc_student_subjects(student_id, academic_year_id);
CREATE INDEX idx_puc_ss_combo ON puc_student_subjects(combination_id);
```

#### `puc_subject_offerings`

Links a subject to a teacher/room for a group of students (can span sections).

> **Offerings solve scaling issues where large student groups must be split across multiple teachers or classrooms.** A subject can have multiple offerings — e.g., Physics-1, Physics-2 or Sanskrit-A, Sanskrit-B, Sanskrit-C. Each offering has its own teacher and acts as an independent teaching unit. A student must belong to exactly ONE offering per subject.

```sql
CREATE TABLE puc_subject_offerings (
    id              SERIAL PRIMARY KEY,
    school_id       INTEGER NOT NULL REFERENCES schools(school_id),
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id),
    subject_id      INTEGER NOT NULL REFERENCES subjects(subject_id),
    teacher_id      INTEGER NOT NULL REFERENCES teachers(teacher_id),
    offering_label  VARCHAR(50),               -- e.g. 'Physics-1', 'Sanskrit-A'
    offering_type   VARCHAR(20) DEFAULT 'theory' CHECK (offering_type IN ('theory', 'practical', 'lab_batch')),
    room_number     VARCHAR(50),
    max_students    INTEGER,
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- A teacher is assigned to an offering, not to a class directly.
-- Students inherit their subject teacher via their offering assignment.
-- A student will consistently be taught by the same teacher for a subject
-- as long as they remain in the same offering.
```

#### `puc_offering_students`

```sql
CREATE TABLE puc_offering_students (
    id              BIGSERIAL PRIMARY KEY,
    offering_id     INTEGER NOT NULL REFERENCES puc_subject_offerings(id),
    student_id      INTEGER NOT NULL REFERENCES students(student_id),
    school_id       INTEGER NOT NULL REFERENCES schools(school_id),
    is_active       BOOLEAN DEFAULT TRUE,
    UNIQUE (offering_id, student_id)
    -- Enforce one offering per student per subject at service layer:
    -- before inserting, verify no active row exists in puc_offering_students
    -- for the same (student_id, subject_id) via offering join.
);
```

#### `puc_instructional_sessions`

Individual scheduled sessions (classes) for attendance tracking.

```sql
CREATE TABLE puc_instructional_sessions (
    id              BIGSERIAL PRIMARY KEY,
    school_id       INTEGER NOT NULL REFERENCES schools(school_id),
    offering_id     INTEGER NOT NULL REFERENCES puc_subject_offerings(id),
    session_date    DATE NOT NULL,
    period_number   SMALLINT,
    session_type    VARCHAR(20) DEFAULT 'theory' CHECK (session_type IN ('theory', 'practical', 'tutorial')),
    start_time      TIME,
    end_time        TIME,
    topic           VARCHAR(255),
    conducted_by    UUID REFERENCES profiles(user_id),
    is_cancelled    BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_puc_is_date ON puc_instructional_sessions(school_id, session_date);
CREATE INDEX idx_puc_is_offering ON puc_instructional_sessions(offering_id, session_date);
```

#### `puc_subject_attendance` (Partitioned by month)

```sql
CREATE TABLE puc_subject_attendance (
    id              BIGSERIAL,
    school_id       INTEGER NOT NULL REFERENCES schools(school_id),
    student_id      INTEGER NOT NULL REFERENCES students(student_id),
    session_id      BIGINT NOT NULL REFERENCES puc_instructional_sessions(id),
    subject_id      INTEGER NOT NULL REFERENCES subjects(subject_id),
    attendance_date DATE NOT NULL,
    status          VARCHAR(10) NOT NULL CHECK (status IN ('present', 'absent', 'late', 'excused')),
    session_type    VARCHAR(20) DEFAULT 'theory',
    is_cascade      BOOLEAN DEFAULT FALSE,          -- TRUE if auto-filled from daily attendance
    recorded_by     UUID REFERENCES profiles(user_id),
    updated_by      UUID REFERENCES profiles(user_id),  -- set on manual override
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (id, attendance_date)
) PARTITION BY RANGE (attendance_date);

CREATE INDEX idx_puc_sa_student_subject ON puc_subject_attendance(student_id, subject_id, attendance_date);
CREATE INDEX idx_puc_sa_school_date ON puc_subject_attendance(school_id, attendance_date);
```

Create monthly partitions using the same pattern as existing `student_attendance_2026_*`.

#### `puc_ia_config`

> **IA structure is not fixed across all colleges and must be configurable per institution.** This table defines the IA components and their weightage for a given school/subject. All components are dynamic — unit tests, assignments, projects, viva, record book, etc.

```sql
CREATE TABLE puc_ia_config (
    id              SERIAL PRIMARY KEY,
    school_id       INTEGER NOT NULL REFERENCES schools(school_id),
    subject_id      INTEGER REFERENCES subjects(subject_id),  -- NULL = applies to all subjects
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id),
    component_name  VARCHAR(50) NOT NULL,   -- e.g. 'unit_test_1', 'assignment', 'viva'
    max_marks       NUMERIC NOT NULL,
    weightage       NUMERIC NOT NULL,       -- contribution toward final 20 marks
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    -- CONSTRAINT: total weightage across all active components for a school/subject/year <= 20
    CHECK (weightage > 0)
);

CREATE INDEX idx_puc_ia_config_school_year ON puc_ia_config(school_id, academic_year_id);
```

**Weightage constraint** (enforced at service layer):

```python
async def validate_ia_config_weightage(school_id: int, subject_id: int, academic_year_id: int):
    configs = await ia_config_repo.list_active(school_id, subject_id, academic_year_id)
    total_weightage = sum(c.weightage for c in configs)
    if total_weightage > 20:
        raise ValidationError(f"Total IA weightage {total_weightage} exceeds maximum of 20")
```

#### `puc_internal_assessments`

> In real-world PUC colleges, all records (attendance, IA, marks, eligibility) must remain editable by authorized users even after submission, but all changes must be auditable.

```sql
CREATE TABLE puc_internal_assessments (
    id              BIGSERIAL PRIMARY KEY,
    school_id       INTEGER NOT NULL REFERENCES schools(school_id),
    student_id      INTEGER NOT NULL REFERENCES students(student_id),
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id),
    subject_id      INTEGER NOT NULL REFERENCES subjects(subject_id),
    ia_config_id    INTEGER REFERENCES puc_ia_config(id),   -- links to configured component
    component_name  VARCHAR(50) NOT NULL,                   -- denormalized for readability
    max_marks       NUMERIC NOT NULL,
    marks_obtained  NUMERIC,
    assessment_date DATE,
    assessed_by     UUID REFERENCES profiles(user_id),
    updated_by      UUID REFERENCES profiles(user_id),      -- last editor (audit)
    remarks         TEXT,
    -- No is_frozen column. Records remain editable; all changes are audited.
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX idx_puc_ia_student_subject ON puc_internal_assessments(student_id, subject_id, academic_year_id);
```

#### `puc_practical_records`

```sql
CREATE TABLE puc_practical_records (
    id              BIGSERIAL PRIMARY KEY,
    school_id       INTEGER NOT NULL REFERENCES schools(school_id),
    student_id      INTEGER NOT NULL REFERENCES students(student_id),
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id),
    subject_id      INTEGER NOT NULL REFERENCES subjects(subject_id),
    experiment_number INTEGER,
    experiment_name VARCHAR(255),
    date_conducted  DATE,
    marks_obtained  NUMERIC,
    max_marks       NUMERIC,
    record_submitted BOOLEAN DEFAULT FALSE,
    viva_marks      NUMERIC,
    examiner_type   VARCHAR(20) CHECK (examiner_type IN ('internal', 'external')),
    remarks         TEXT,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);
```

#### `puc_board_exam_attempts`

```sql
CREATE TABLE puc_board_exam_attempts (
    id              BIGSERIAL PRIMARY KEY,
    school_id       INTEGER NOT NULL REFERENCES schools(school_id),
    student_id      INTEGER NOT NULL REFERENCES students(student_id),
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id),
    subject_id      INTEGER NOT NULL REFERENCES subjects(subject_id),
    puc_year        SMALLINT NOT NULL CHECK (puc_year IN (1, 2)),  -- 1st PUC or 2nd PUC
    attempt_number  SMALLINT NOT NULL CHECK (attempt_number IN (1, 2, 3)),
    theory_marks    NUMERIC,
    theory_max      NUMERIC NOT NULL DEFAULT 70,
    practical_marks NUMERIC,
    practical_max   NUMERIC DEFAULT 30,
    ia_marks        NUMERIC,
    ia_max          NUMERIC DEFAULT 20,
    total_marks     NUMERIC GENERATED ALWAYS AS (
        COALESCE(theory_marks, 0) + COALESCE(practical_marks, 0) + COALESCE(ia_marks, 0)
    ) STORED,
    total_max       NUMERIC GENERATED ALWAYS AS (theory_max + COALESCE(practical_max, 0) + ia_max) STORED,
    is_pass         BOOLEAN,
    result_date     DATE,
    hall_ticket_no  VARCHAR(50),
    is_best_attempt BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (school_id, student_id, academic_year_id, subject_id, attempt_number)
);

CREATE INDEX idx_puc_bea_student ON puc_board_exam_attempts(student_id, academic_year_id);
CREATE INDEX idx_puc_bea_best ON puc_board_exam_attempts(student_id, academic_year_id, is_best_attempt)
    WHERE is_best_attempt = TRUE;
```

#### `puc_eligibility_snapshots`

Captures eligibility status at board exam registration time.

```sql
CREATE TABLE puc_eligibility_snapshots (
    id              BIGSERIAL PRIMARY KEY,
    school_id       INTEGER NOT NULL REFERENCES schools(school_id),
    student_id      INTEGER NOT NULL REFERENCES students(student_id),
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id),
    subject_id      INTEGER NOT NULL REFERENCES subjects(subject_id),
    snapshot_date   DATE NOT NULL DEFAULT CURRENT_DATE,
    total_theory_sessions   INTEGER NOT NULL,
    attended_theory_sessions INTEGER NOT NULL,
    theory_attendance_pct   NUMERIC NOT NULL,
    total_practical_sessions  INTEGER,
    attended_practical_sessions INTEGER,
    practical_attendance_pct  NUMERIC,
    ia_marks_frozen NUMERIC,
    is_eligible     BOOLEAN NOT NULL,
    ineligibility_reason TEXT,
    created_at      TIMESTAMPTZ DEFAULT NOW()
);
```

### 3.2 Schema Diagram (Key Relationships)

```
students ─────────┬───── puc_student_subjects ───── puc_combinations
                  │              │                       │
                  │              │                 puc_combination_subjects
                  │              │                       │
                  │              └──────────────── subjects (shared)
                  │
                  ├───── puc_subject_attendance ──── puc_instructional_sessions
                  │                                        │
                  │                                  puc_subject_offerings
                  │                                        │
                  │                                    teachers (shared)
                  │
                  ├───── puc_internal_assessments
                  │
                  ├───── puc_practical_records
                  │
                  ├───── puc_board_exam_attempts
                  │
                  └───── puc_eligibility_snapshots
```

### 3.3 Impact on Existing Tables

**Zero schema changes to existing tables.** The only change is JSONB content within `schools.configuration` (additive, no column change).

Existing tables that PUC reads (never writes):
- `schools` — for school_id, configuration
- `students` — for student_id, current_class_id
- `teachers` — for teacher_id
- `subjects` — PUC subjects are normal subject rows
- `streams` — PUC streams are normal stream rows
- `classes` — PUC sections are class rows with grade_level 11 or 12
- `academic_years` — shared
- `profiles` — shared

**Timetable isolation guarantee:** The solver reads `classes`, `class_subjects`, `teacher_subjects`, and `timetable_constraint_profiles`. None of these are modified. PUC tables have the `puc_` prefix and no FK relationships to any `timetable_*` table.

---

## 4. Attendance System Design

### 4.1 Dual-Mode Architecture

```
┌──────────────────────────────────────────────────┐
│              AttendanceRouter                      │
│  POST /api/v1/attendance/mark                      │
│                                                    │
│  if is_puc_school(school_config):                  │
│      → PUCAttendanceService                        │
│  else:                                             │
│      → ClassAttendanceService (existing)            │
└──────────────────────────────────────────────────┘
```

For PUC schools, the frontend sends subject-level attendance. For K–10 schools, existing class-level daily attendance continues unchanged.

### 4.2 PUC Attendance Flow

**Teacher marks attendance per session:**

1. Teacher opens session (identified by `puc_instructional_sessions.id`).
2. System resolves enrolled students via `puc_offering_students` for the offering.
3. Teacher marks present/absent/late per student.
4. Rows written to `puc_subject_attendance`.

**API:**

```
POST /api/v1/puc/attendance/mark
{
    "session_id": 4521,
    "entries": [
        {"student_id": 101, "status": "present"},
        {"student_id": 102, "status": "absent"},
        ...
    ]
}
```

### 4.3 Daily-to-Subject Cascading (Hybrid Schools)

**Attendance priority hierarchy:**

1. `puc_subject_attendance` — highest priority (explicitly recorded per-session)
2. `student_attendance` (daily) — fallback/default via cascade
3. No data → `unknown` (not treated as absent)

> Daily attendance acts as a default filler and must **never** override explicitly recorded subject attendance.

For `institution_type = "hybrid"` (schools running both K–10 and PUC), a daily attendance mark can cascade to create subject attendance records:

```python
async def cascade_daily_to_subject(
    student_id: int,
    date: date,
    daily_status: str,
    school_id: int,
):
    """
    If a student has PUC subject enrollments AND daily attendance is marked,
    auto-create subject attendance for all sessions on that date
    with the same status, ONLY if no explicit subject attendance already exists.
    is_cascade=True marks these as defaults — teachers can override per-session.
    """
    sessions = await get_sessions_for_student_on_date(student_id, date)
    for session in sessions:
        existing = await get_subject_attendance(student_id, session.id)
        if existing and not existing.is_cascade:
            continue  # never overwrite explicit subject-level entry
        await upsert_subject_attendance(
            student_id=student_id,
            session_id=session.id,
            subject_id=session.offering.subject_id,
            status=daily_status,
            attendance_date=date,
            is_cascade=True,  # audit flag: marks this as auto-filled
        )
```

**Override:** A teacher can always override any attendance entry (cascaded or not) via the subject attendance endpoint. The `is_cascade` flag is set to `False` on override, and `updated_by` / `updated_at` are recorded for audit.

### 4.4 Eligibility Computation (75% Rule)

```python
async def compute_subject_eligibility(
    student_id: int,
    subject_id: int,
    academic_year_id: int,
    session_type: str = "theory",  # or "practical"
) -> EligibilityResult:
    """
    Returns:
        total_sessions, attended, percentage, is_eligible, shortfall
    """
    total = await count_sessions(student_id, subject_id, academic_year_id, session_type)
    attended = await count_attended(student_id, subject_id, academic_year_id, session_type)

    pct = (attended / total * 100) if total > 0 else 0
    is_eligible = pct >= 75.0
    shortfall = max(0, math.ceil(0.75 * total) - attended) if not is_eligible else 0

    return EligibilityResult(
        total_sessions=total,
        attended_sessions=attended,
        attendance_percentage=round(pct, 2),
        is_eligible=is_eligible,
        sessions_short=shortfall,
    )
```

**Endpoints:**

```
GET /api/v1/puc/attendance/eligibility/{student_id}
    → per-subject eligibility for all enrolled subjects

GET /api/v1/puc/attendance/eligibility/class/{class_id}
    → bulk eligibility report for all students in a section

GET /api/v1/puc/attendance/deficiency-list/{class_id}
    → students below 75% in any subject (for parent alerts)
```

### 4.5 Practical Attendance Bonus (2025-26 Rule)

```python
def compute_practical_ia_bonus(attendance_pct: float) -> int:
    """Per 2025-26 PUE rule: 75%+ attendance → +5 marks in practical IA."""
    if attendance_pct >= 75.0:
        return 5
    return 0
```

This bonus is applied during IA marks finalization, not during attendance marking.

### 4.6 Audit & Indexing

- `puc_subject_attendance` is partitioned by `attendance_date` (monthly), same strategy as existing `student_attendance_2026_*`.
- Composite index on `(student_id, subject_id, attendance_date)` for eligibility queries.
- `recorded_by` tracks who marked attendance.
- `updated_at` tracks corrections.
- All changes logged to existing `audit_logs` via the same audit middleware.

---

## 5. Exam System Design

### 5.1 Internal Assessment (IA) Module

**20 marks per subject.** The IA structure is **configurable per school** via `puc_ia_config`. Default examples:

| Component | Example Max Marks | Example Weightage |
|---|---|---|
| Unit Test 1 | 20 | 5 |
| Unit Test 2 | 20 | 5 |
| Unit Test 3 | 20 | 5 |
| Assignment | 10 | 3 |
| Viva / Record Book | 10 | 2 |

> Component names, max marks, and weightages are school-defined. The system dynamically scales each component: `(marks_obtained / max_marks) * weightage`. Total weightage across all components must not exceed 20.

The IA schema in `puc_internal_assessments` stores each component separately. The service computes the aggregate using the configured weightages:

```python
async def compute_ia_total(
    student_id: int,
    subject_id: int,
    academic_year_id: int,
    attendance_pct: float,
) -> IAResult:
    components = await ia_repo.list_by_student_subject(student_id, subject_id, academic_year_id)
    # Load IA config for this school/subject/year
    configs = await ia_config_repo.list_active(
        school_id=components[0].school_id,
        subject_id=subject_id,
        academic_year_id=academic_year_id,
    )
    config_map = {c.component_name: c for c in configs}

    scaled_total = 0.0
    for comp in components:
        cfg = config_map.get(comp.component_name)
        if cfg and cfg.max_marks > 0:
            # Scale: (marks_obtained / max_marks) * weightage
            scaled_total += (comp.marks_obtained or 0) / cfg.max_marks * cfg.weightage

    # Add practical attendance bonus
    bonus = compute_practical_ia_bonus(attendance_pct)
    return IAResult(
        raw_total=sum(c.marks_obtained or 0 for c in components),
        scaled=round(scaled_total, 2),
        bonus=bonus,
        final=min(20, round(scaled_total + bonus, 2)),
    )
```

**Soft-lock model:** IA records are **always editable** by authorized users. There is no hard freeze. All edits are tracked via `updated_by` and `updated_at` on each `puc_internal_assessments` row, and logged to `audit_logs`. The eligibility snapshot (Section 3.1 `puc_eligibility_snapshots`) captures a point-in-time view of IA marks at registration time — if IA changes after the snapshot, a new snapshot must be generated.

### 5.2 Board Exam Attempts

`puc_board_exam_attempts` tracks up to 3 attempts per subject per year.

**Best-of logic:**

```python
async def mark_best_attempt(student_id: int, subject_id: int, academic_year_id: int):
    attempts = await bea_repo.list_attempts(student_id, subject_id, academic_year_id)
    # Clear previous best
    for a in attempts:
        a.is_best_attempt = False
    # Find best by total_marks
    best = max(attempts, key=lambda a: a.total_marks or 0)
    best.is_best_attempt = True
    await db.flush()
```

**Passing criteria (2025-26):**

```python
def check_pass(attempt: BoardExamAttempt) -> bool:
    """
    30% per subject (theory + IA/practical combined).
    For practical subjects: theory_marks >= 21/70, combined >= 35/100.
    For non-practical: theory + IA >= 24/80 or as per scheme.
    Overall: 33% aggregate across all 6 subjects.
    """
    combined = (attempt.theory_marks or 0) + (attempt.practical_marks or 0) + (attempt.ia_marks or 0)
    combined_max = attempt.theory_max + (attempt.practical_max or 0) + attempt.ia_max
    return combined >= (0.30 * combined_max)
```

**Eligibility gating (validated but editable):** Before registering for a board exam attempt, the system checks:
1. IA marks entered and total is non-zero (not required to be frozen — editable after registration with audit trail).
2. Subject attendance ≥ 75% (theory AND practical separately).
3. Minimum practical experiments completed.

All checks are advisory at service layer. Overrides by authorized roles are logged to `audit_logs`.

### 5.3 Practical Records

`puc_practical_records` tracks individual experiments per student per subject.

**Compliance check:**

```python
async def check_practical_completion(student_id, subject_id, academic_year_id) -> PracticalStatus:
    records = await pr_repo.list_by_student_subject(student_id, subject_id, academic_year_id)
    completed = sum(1 for r in records if r.record_submitted)
    required = get_minimum_experiments(subject_id)  # from subject config
    return PracticalStatus(
        completed=completed,
        required=required,
        is_complete=completed >= required,
        record_submitted=all(r.record_submitted for r in records),
    )
```

### 5.4 Report Card Aggregation

For PUC, the report card engine uses best attempts:

```python
async def generate_puc_report(student_id, academic_year_id):
    subjects = await puc_ss_repo.list_by_student(student_id, academic_year_id)
    results = []
    total_obtained = 0
    total_max = 0

    for subj in subjects:
        best = await bea_repo.get_best_attempt(student_id, subj.subject_id, academic_year_id)
        if best:
            results.append(SubjectResult(
                subject=subj,
                theory=best.theory_marks,
                practical=best.practical_marks,
                ia=best.ia_marks,
                total=best.total_marks,
                max=best.total_max,
                is_pass=check_pass(best),
            ))
            total_obtained += best.total_marks or 0
            total_max += best.total_max or 0

    aggregate_pct = (total_obtained / total_max * 100) if total_max > 0 else 0
    overall_pass = aggregate_pct >= 33.0 and all(r.is_pass for r in results)

    return PUCReportCard(
        student_id=student_id,
        results=results,
        aggregate_percentage=round(aggregate_pct, 2),
        overall_pass=overall_pass,
    )
```

---

## 6. Timetable Strategy (With Constraint)

### 6.1 The Constraint

The existing timetable solver:
- Reads from `classes`, `class_subjects`, `teacher_subjects`, `timetable_constraint_profiles`.
- Writes to `timetable_solver_jobs`, `timetable_generated`, `timetable_locks`, `timetable_swap_audit`.
- Uses CP-SAT with decision variables `x[(section, day, period, subject)]` and `t[(section, day, period, subject, teacher)]`.
- Input is either Excel upload (parsed to JSON) or direct JSON.
- **None of this can be modified.**

### 6.2 PUC Scheduling Options

**Option A: Manual Schedule Entry (Recommended for MVP)**

PUC colleges typically have simpler, more stable schedules than K–10 schools. A manual entry interface writes directly to a new `puc_schedule` table:

```sql
CREATE TABLE puc_schedule (
    id              SERIAL PRIMARY KEY,
    school_id       INTEGER NOT NULL REFERENCES schools(school_id),
    academic_year_id INTEGER NOT NULL REFERENCES academic_years(id),
    offering_id     INTEGER NOT NULL REFERENCES puc_subject_offerings(id),
    day_of_week     SMALLINT NOT NULL CHECK (day_of_week >= 1 AND day_of_week <= 7),
    period_number   SMALLINT NOT NULL,
    start_time      TIME,
    end_time        TIME,
    room_number     VARCHAR(50),
    is_active       BOOLEAN DEFAULT TRUE,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (school_id, academic_year_id, offering_id, day_of_week, period_number)
);

-- Conflict detection index
CREATE INDEX idx_puc_sched_teacher_slot ON puc_schedule(school_id, day_of_week, period_number);
```

**Conflict detection** (service-level, not solver):

```python
async def validate_puc_schedule_entry(entry: PUCScheduleCreate) -> list[Conflict]:
    conflicts = []
    # Teacher double-booking
    existing = await sched_repo.find_by_teacher_slot(
        teacher_id=entry.offering.teacher_id,
        day=entry.day_of_week,
        period=entry.period_number,
    )
    if existing:
        conflicts.append(Conflict(type="teacher_overlap", detail=...))

    # Room double-booking
    if entry.room_number:
        room_clash = await sched_repo.find_by_room_slot(
            room=entry.room_number,
            day=entry.day_of_week,
            period=entry.period_number,
        )
        if room_clash:
            conflicts.append(Conflict(type="room_overlap", detail=...))

    return conflicts
```

**Option B: Future — Separate PUC Solver (Post-MVP)**

If automated scheduling becomes necessary, build a separate lightweight solver in `modules/puc/solver/` that:
- Reads from `puc_subject_offerings`, `puc_offering_students`, `teachers`.
- Writes to `puc_schedule`.
- Has its own job queue and worker.
- Shares NO code with the K–10 solver.

This is a separate project and not in scope for the initial PUC rollout.

### 6.3 Session Generation from Schedule

Once `puc_schedule` has entries, a daily cron job (or on-demand endpoint) generates `puc_instructional_sessions` for each working day:

```python
async def generate_sessions_for_date(school_id: int, date: date):
    day_of_week = date.isoweekday()  # 1=Monday
    schedule_entries = await sched_repo.list_by_school_day(school_id, day_of_week)
    for entry in schedule_entries:
        await session_repo.upsert(
            school_id=school_id,
            offering_id=entry.offering_id,
            session_date=date,
            period_number=entry.period_number,
            session_type=entry.offering.offering_type,
            start_time=entry.start_time,
            end_time=entry.end_time,
        )
```

This ensures attendance tracking has concrete session records to reference.

### 6.4 Solver Isolation Guarantee

| Aspect | Guarantee |
|---|---|
| Table reads | Solver reads `classes`, `class_subjects`, `teacher_subjects`. PUC tables use `puc_` prefix — invisible to solver. |
| Table writes | Solver writes `timetable_solver_jobs`, `timetable_generated`. PUC writes `puc_schedule`. No overlap. |
| Grade band filter | Solver already supports `grade_band` in constraints (e.g., solve only grades 1–10). PUC grades 11–12 are naturally excluded when schools use this filter. |
| Excel upload | PUC schedule is entered via API, not Excel. No parser conflict. |
| Subject data | PUC subjects exist in `subjects` table but are only referenced by `puc_combination_subjects`, not `class_subjects`. Solver reads `class_subjects` → PUC subjects never appear in solver input. |

---

## 7. Migration Roadmap

### Phase M0: Foundation (Week 1-2)

**Goal:** Database tables and module skeleton.

1. Create migration files for all `puc_*` tables.
2. Create `modules/puc/` directory with standard structure:
   ```
   modules/puc/
     models/
       combination.py
       combination_subject.py
       student_subject.py
       subject_offering.py
       offering_student.py
       instructional_session.py
       subject_attendance.py
       internal_assessment.py
       practical_record.py
       board_exam_attempt.py
       eligibility_snapshot.py
       schedule.py
     schemas/
     repositories/
     services/
     api/
   ```
3. Register models in `model_registry.py` (additive import).
4. Add `puc` to `modules` table: `INSERT INTO modules (slug, name, category, default_enabled) VALUES ('puc', 'PUC College', 'academic', false);`
5. Add `require_module('puc')` dependency guard.
6. **Test:** Run existing K–10 test suite → 100% pass. Verify solver runs unaffected.

### Phase M1: Combinations & Enrollment (Week 3-4)

**Goal:** Students can be enrolled with subject combinations.

1. CRUD for `puc_combinations` and `puc_combination_subjects`.
2. Combination validation service:
   - Exactly 2 Part I subjects (1 must be English).
   - Exactly 4 Part II subjects.
   - Only sanctioned combinations.
3. Student enrollment service:
   - Given a student + combination, creates `puc_student_subjects` rows.
   - Validates against combination rules.
4. Admin UI for combination management.
5. **Test:** Enroll 50 test students across PCMB, PCMC, CEBA. Verify correct subject assignment.

### Phase M2: Subject Attendance (Week 5-7)

**Goal:** Per-subject attendance tracking with eligibility computation.

1. Subject offerings CRUD.
2. Instructional session generation (from `puc_schedule`).
3. PUC schedule manual entry with conflict detection.
4. Subject attendance marking endpoint.
5. Eligibility computation service.
6. Deficiency list endpoint.
7. Monthly partition creation (add to existing `partition_maintenance.py` scheduler).
8. **Test:** Mark 30 days of attendance for test students. Verify eligibility calculation matches manual check.

### Phase M3: IA & Exams (Week 8-10)

**Goal:** Internal assessments, practical tracking, and board exam support.

1. IA config CRUD (`puc_ia_config`) — admin defines components, max marks, and weightages per school/subject.
2. Internal assessment CRUD + dynamic weighted aggregation service.
3. Practical record CRUD + completion check.
4. Board exam attempt CRUD + best-of logic.
5. Eligibility gating service (attendance + IA + practicals → eligible for board exam).
6. Eligibility snapshot creation.
7. PUC report card generation service.
8. **Test:** Full lifecycle — enrollment → attendance → IA → practical → board exam → report card.

### Phase M4: Polish & Production (Week 11-12)

**Goal:** Production readiness.

1. Fee extension: Add `combination_id` to fee assignment logic (new `puc_fee_rules` or extend `class_fee_assignments` with optional `combination_id`).
2. Bulk enrollment import (CSV).
3. SATS portal export job.
4. Parent-facing eligibility alerts (via existing communication module).
5. Admin dashboard with PUC-specific reports.
6. Load testing with 500 students × 6 subjects × 220 days × 5 sessions/day = 3.3M attendance rows.
7. Security audit: verify school isolation on all PUC endpoints.

### Rollout Strategy

1. **Feature flag:** `school_modules.module_id = puc_module_id, enabled = true`.
2. **First deploy:** Single pilot PUC college. Monitor for 2 weeks.
3. **Gradual rollout:** Enable for additional schools via `school_modules`.
4. **Hybrid schools:** Schools with both K–10 and PUC sections set `institution_type = "hybrid"`. K–10 grades use existing system; grade 11–12 use PUC module. Both coexist.

---

## 8. Risk Analysis

### 8.1 Risks and Mitigations

| # | Risk | Severity | Mitigation |
|---|---|---|---|
| R1 | Solver accidentally picks up PUC subjects via `class_subjects` | **Critical** | PUC subjects are NEVER inserted into `class_subjects`. They only exist in `puc_combination_subjects` and `puc_student_subjects`. Even if a class row exists for grade 11, without `class_subjects` entries, the solver has no subjects to schedule. |
| R2 | PUC attendance partitions not created | High | Add PUC partition creation to existing `partition_maintenance.py` scheduled job. Same cron, same pattern. |
| R3 | IA marks edited after board exam registration | Medium | Soft-lock model: edits are allowed but all changes are recorded in `audit_logs` with `updated_by` / `updated_at`. `puc_eligibility_snapshots` captures a point-in-time IA value at registration; if IA changes post-snapshot, a new snapshot is required before board exam finalization. |
| R4 | Attendance percentage edge case: 0 sessions conducted | Medium | Division guard: `pct = (attended/total*100) if total > 0 else 0`. Zero sessions = 0% = ineligible (correct behavior — no sessions conducted means student didn't attend). |
| R5 | Concurrent attendance marking (same session, two teachers) | Medium | `UNIQUE(session_id, student_id)` constraint on `puc_subject_attendance` (implied via session_id FK + student composite). Use `ON CONFLICT DO UPDATE` for upsert semantics. |
| R6 | PUC fee logic conflicts with existing fee engine | Medium | PUC fees use existing `fee_components` and `fee_templates` — just with different `class_fee_assignments` rows pointing to PUC classes. No structural change to fee engine. |
| R7 | Performance: eligibility query over full year attendance | Medium | Materialized view or cached eligibility computation. Index on `(student_id, subject_id, attendance_date)`. For 500 students × 6 subjects × 220 days = 660K rows — well within PostgreSQL capability with proper indexing. |
| R8 | Cross-school data leak via PUC endpoints | Critical | All PUC repositories extend `BaseRepository` with `school_id_field = 'school_id'`. Same automatic filtering as all existing modules. Supabase RLS as second layer. |
| R9 | Model registry import order | Low | PUC models reference `schools`, `students`, `teachers`, `subjects` — all already loaded first. Add PUC imports after student module in `model_registry.py`. |
| R10 | Hybrid school: student in both K–10 attendance and PUC attendance | Low | Not possible by design. A student's `current_class_id` points to either a K–10 class (grade ≤ 10) or a PUC class (grade 11/12). The `institution_type` or grade check determines which attendance path is used. |

### 8.2 What Will NOT Break

| System | Why Safe |
|---|---|
| Timetable solver | No input contract changes. No table schema changes. PUC tables use `puc_` prefix. Solver reads `class_subjects` which has no PUC entries. |
| K–10 attendance | `student_attendance` table untouched. Existing service/repository unchanged. |
| K–10 exams | `exams`, `marks`, `student_report_cards` untouched. |
| Fee engine | Additive only — new fee assignments for PUC classes. Existing assignments unchanged. |
| Auth/RBAC | Same JWT, same `require_module()` pattern. PUC is just another module slug. |
| Communication | Announcements can target PUC classes via existing `class_id` filter. |

---

## Appendix A: Module File Structure

```
app/modules/puc/
├── __init__.py
├── models/
│   ├── __init__.py
│   ├── combination.py              # PUCCombination
│   ├── combination_subject.py      # PUCCombinationSubject
│   ├── student_subject.py          # PUCStudentSubject
│   ├── subject_offering.py         # PUCSubjectOffering
│   ├── offering_student.py         # PUCOfferingStudent
│   ├── instructional_session.py    # PUCInstructionalSession
│   ├── subject_attendance.py       # PUCSubjectAttendance
│   ├── ia_config.py                # PUCIAConfig
│   ├── internal_assessment.py      # PUCInternalAssessment
│   ├── practical_record.py         # PUCPracticalRecord
│   ├── board_exam_attempt.py       # PUCBoardExamAttempt
│   ├── eligibility_snapshot.py     # PUCEligibilitySnapshot
│   └── schedule.py                 # PUCSchedule
├── schemas/
│   ├── __init__.py
│   ├── combination.py
│   ├── attendance.py
│   ├── assessment.py
│   ├── exam.py
│   └── schedule.py
├── repositories/
│   ├── __init__.py
│   ├── combination_repository.py
│   ├── student_subject_repository.py
│   ├── attendance_repository.py
│   ├── ia_config_repository.py
│   ├── assessment_repository.py
│   ├── exam_repository.py
│   └── schedule_repository.py
├── services/
│   ├── __init__.py
│   ├── combination_service.py
│   ├── enrollment_service.py
│   ├── attendance_service.py
│   ├── eligibility_service.py
│   ├── ia_service.py
│   ├── exam_service.py
│   ├── report_service.py
│   └── schedule_service.py
└── api/
    ├── __init__.py
    ├── combination_router.py
    ├── enrollment_router.py
    ├── attendance_router.py
    ├── assessment_router.py
    ├── exam_router.py
    ├── schedule_router.py
    └── report_router.py
```

## Appendix B: API Surface Summary

All under `/api/v1/puc/`, guarded by `require_module('puc')`.

| Method | Path | Purpose |
|---|---|---|
| POST | `/combinations` | Create combination |
| GET | `/combinations` | List combinations |
| GET | `/combinations/{id}` | Get combination with subjects |
| POST | `/enrollment/enroll` | Enroll student in combination |
| GET | `/enrollment/student/{id}` | Get student's subjects |
| POST | `/schedule` | Create schedule entry |
| GET | `/schedule` | Get full schedule |
| POST | `/schedule/validate` | Validate entry for conflicts |
| POST | `/attendance/mark` | Mark subject attendance |
| GET | `/attendance/eligibility/{student_id}` | Per-subject eligibility |
| GET | `/attendance/deficiency-list/{class_id}` | Deficiency report |
| GET  | `/assessments/ia/config` | List IA components config for school |
| POST | `/assessments/ia/config` | Create/update IA component config |
| POST | `/assessments/ia` | Record IA component (always editable, audited) |
| GET  | `/assessments/ia/snapshot/{student_id}/{subject_id}` | Get eligibility snapshot with IA at point-in-time |
| POST | `/assessments/practical` | Record practical |
| GET | `/assessments/practical/status/{student_id}/{subject_id}` | Practical completion |
| POST | `/exams/attempt` | Record board exam attempt |
| POST | `/exams/mark-best` | Compute best attempt |
| GET | `/exams/eligibility-check/{student_id}` | Pre-registration check |
| POST | `/exams/eligibility-snapshot` | Freeze eligibility |
| GET | `/reports/student/{student_id}` | PUC report card |
| GET | `/reports/class/{class_id}` | Class-wise results |

---

*End of PUC Overlay Architecture Roadmap*
