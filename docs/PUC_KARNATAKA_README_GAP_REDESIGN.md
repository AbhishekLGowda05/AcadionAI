# Acadion AI → Karnataka PUC (11th/12th) Enablement
## Deep architecture reconstruction, gap analysis, and redesign plan (no code changes)

> Scope: This document is an architectural design + migration plan to extend Acadion AI (built for K–10 schools) to fully support **Karnataka PUC** (First/Second PUC) colleges, including **subject combinations**, **subject-wise attendance eligibility**, **board-style exams with multiple attempts**, **internal assessment + practical compliance**, and cascading impacts across the ERP platform.

---

## 0) Executive summary

Acadion AI today is a **class-centric ERP**:

- **Student is anchored to one `classes` row** (`students.current_class_id`)
- Teaching is anchored to **`class_subjects`** (class ↔ subject, optional `stream_id`)
- Scheduling is anchored to **`timetable`** (class_id + period_id + day_of_week → subject_id + teacher_id)
- Attendance is **daily per student per class** (`student_attendance`: student_id + class_id + date + status)
- Exams are **exam event centric**, mapped to classes (`exams` + `exam_class_mapping`) and marks are stored as `(student_id, exam_id, subject_id[, component_id])`
- Fees are **class-fee-template centric** (`class_fee_structure` + fee templates/components) with student overrides

This model works for K–10 where subjects are effectively uniform for a class. Karnataka PUC is **combination-centric** (students in the same “class/section” may study different optionals and even different second languages), and compliance hinges on **per-subject attendance and board-aligned assessment structures**.

### The core architectural mismatch

PUC needs a **subject-offering** layer (who studies what, taught by whom, scheduled when) that is *not* representable as “one class has one subject set”.

**Recommendation:** Extend the platform with a new “offering/group” layer and PUC-specific academic entities. This is a **partial rewrite** of the *academic delivery model* (attendance + timetable + exams + fees assignment), while keeping the existing layered architecture, multi-tenancy, finance engine, and much of the academic engine foundations.

---

## 1) Current system architecture (as-is)

### 1.1 Architectural style and design philosophy

**Design philosophy:** multi-tenant SaaS ERP with strict school isolation, layered backend, module-router architecture, and “class as the primary academic container”.

**Request flow (backend):**

```
Client
  │
  ▼
FastAPI app (`backend/app/main.py`)
  │  Middleware stack (outer → inner)
  │  - BodySizeLimitMiddleware
  │  - AuthenticationMiddleware (JWT → request.state.user_id, school_id, role)
  │  - SchoolContextMiddleware (enforces tenant context)
  │  - RateLimiterMiddleware
  ▼
API router registry (`backend/app/api/router.py`)
  │
  ├─ /api/v1/core
  ├─ /api/v1 (Academic module endpoints)
  ├─ /api/v1/students (Student Management module)
  ├─ /api/v1/hr
  ├─ /api/v1/finance
  └─ /api/v1/communication
  ▼
Routes (thin)
  ▼
Services (transaction boundary: commit/rollback)
  ▼
Repositories (pure data access; flush-only)
  ▼
PostgreSQL (Supabase) + RLS + triggers + partitions (attendance, audit, AI usage, etc.)
```

### 1.2 Modules involved in PUC enablement

Based on current code + schema, the PUC upgrade touches:

- **Academic**: streams, subjects, classes, exams, marks, report cards, teacher authorization, subject components, exam scope
- **Student Management**: enrollment, class history, student lifecycle, reporting and exports
- **Attendance**: currently only staff attendance is implemented in backend; student attendance exists in DB but lacks first-class backend domain API/service
- **Timetable**: DB table exists; backend timetable module appears not fully implemented (academic has `class_periods`, but no full timetable service/router)
- **Finance**: class-linked fee structures and invoicing; must support combination/subject/lab variations
- **HR**: teacher records and assignments (drives who teaches what)
- **Communication**: deficiency alerts, exam eligibility alerts, IA deadlines
- **Infra/Workers**: partition maintenance, report generation

### 1.3 Current academic data model wiring (tables + implied graph)

This is reconstructed from `supabase/migrations/20260208200310_remote_schema.sql` plus ORM models in `backend/app/modules/*/models/`.

#### Core entities and relationships (as-is)

```
schools (school_id)  ─────────────┐
                                 │
academic_years (id, school_id)   │
                                 │
classes (class_id, school_id, academic_year_id, grade_level, section, stream_id?)
  │
  ├─ class_subjects (id, class_id, subject_id, stream_id?, is_elective?, primary_teacher_id?)
  │      │
  │      └─ subjects (subject_id, school_id, name, category, ...)
  │
  ├─ timetable (id, school_id, academic_year_id, class_id, period_id, day_of_week, subject_id?, teacher_id?)
  │      │
  │      └─ class_periods (period_id, school_id, academic_year_id, start_time, end_time, ordering, ...)
  │
  └─ exam_class_mapping (id, exam_id, class_id)
         │
         └─ exams (id, school_id, academic_year_id, exam_type_id?, start_date, end_date, ...)
                │
                └─ exam_types (exam_type_id, school_id, type_name, code, weightage?, term_number?, sequence_order?, assessment_category)
                       │
                       └─ subject_exam_components (component definitions per subject/exam type/grade range)

students (student_id, user_id, school_id, current_class_id?, admission_number, roll_number, ...)
  │
  ├─ class_history (student_id, class_id, academic_year_id, is_current, reason, ...)
  │
  ├─ marks (student_id, exam_id, subject_id, component_id?, marks_obtained, max_marks, ...)
  │
  └─ student_attendance (student_id, class_id, date, status, late_minutes, ...)
       (partitioned by month on date)
```

#### What “stream” means today

Streams exist and can be attached to:

- `classes.stream_id` (primarily grades 11–12 “Science/Commerce/Arts”)
- `class_subjects.stream_id` (optional stream context on a class-subject mapping)
- `stream_subjects` (subjects belonging to a stream)

**Key limitation:** streams do not model **combinations**. A stream is “Science”, but PUC needs “Science → (PCMB/PCMC/PCME/...)” with student-level choice and subgroup scheduling.

### 1.4 Current implicit assumptions baked into the system

These assumptions are not necessarily written as rules, but they are encoded into data model keys and joins.

- **Assumption A: One student belongs to one class section at a time**
  - Encoded in `students.current_class_id` and daily attendance requiring a single `class_id`.

- **Assumption B: A class is the unit of curriculum delivery**
  - `class_subjects` maps what a class studies, and downstream systems assume a subject exists “for the class”.

- **Assumption C: Timetable is class-based**
  - `timetable` rows are keyed by `class_id`, not by “group / combination / offering”.

- **Assumption D: Attendance is class-based and daily**
  - `student_attendance` captures a daily status for the student + class + date (no subject dimension).

- **Assumption E: Exams are created for classes (not for groups)**
  - `exam_class_mapping` is class-based; “expected subjects” are derived using `exam_subject_scope` as class+subject list.

- **Assumption F: Fees are assigned at class level**
  - `class_fee_structure` assigns fee templates to a class; PUC needs fees varying by combination (labs, optional add-ons).

These are the *exact points* where PUC requirements break the current structure.

---

## 2) Karnataka PUC domain model (Karnataka specific)

This section is the target domain truth the system must represent. (You already captured many of these points in `backend/puc.txt`; this expands them into implementable entities and workflows.)

### 2.1 Program structure: First PUC vs Second PUC

- **First PUC (11th)** and **Second PUC (12th)** are separate academic years of the same program.
- Promotion is “First → Second” with board rules; failures can lead to repeat/attempt scenarios.

### 2.2 Subject structure: Part I and Part II

PUC subjects are structurally divided into:

**Part I (Languages)**
- Language 1: English (compulsory in almost all cases)
- Language 2: chosen from sanctioned list (Kannada, Hindi, Sanskrit, Tamil, Telugu, Urdu, French, etc.)

**Part II (Optionals)**
- 4 optionals determined by combination, usually tied to stream
  - Science: Physics, Chemistry + (Math/Biology/CS/Electronics/Statistics/etc.)
  - Commerce: Accountancy, Business Studies + (Economics/Statistics/CS/Basic Math/etc.)
  - Arts: wide matrix

### 2.3 Combination system (PCMB, PCMC, CEBA, …)

PUC operations are combination-driven:

- A “Combination” is a sanctioned set of Part II optionals.
- A student’s academic delivery is: **(Part I language set) + (Part II optional set)**.

Important real-world constraints:

- Colleges often run **multiple “sections” per year**, but subject delivery may be **re-grouped**:
  - Second language groups (Kannada/Hindi/etc.) mix students across sections
  - Optional groups (e.g., Biology practical batch, CS lab batch) mix and split students

### 2.4 Attendance rules (compliance-critical)

Board eligibility typically requires:

- **≥ 75% attendance per subject**
- For practical subjects: theory attendance and practical attendance may be tracked separately (college/board audit expectations)

This implies:

- Attendance must be captured at least at the level of “subject session / period / lab session”.
- Eligibility is computed per student per subject (and possibly separately per component: theory/practical).

### 2.5 Exam system: board-driven, multiple attempts, best score logic

PUC board exams have a structure that differs from school “exam calendar”:

- **Board/public exams** as authoritative outcome
- **Multiple exam opportunities/attempts per academic cycle** (commonly referred as Exam 1/2/3)
- Result processing may require **best-of attempts** logic per subject, plus pass criteria.

The system must store:

- each attempt (per student, per subject) and its marks components
- which attempt counts as “final” for mark card / pass/fail / promotion

### 2.6 Internal assessment (IA) + practicals

PUC requires strict structures for:

- **Internal Assessment** (often 20 marks for many subjects; can be derived from unit tests/assignments/projects/viva/record work depending on subject)
- **Practicals** (science lab practicals; record books; experiments completed; external examiner flags)

Implications:

- IA is not simply “another exam”; it is a board-defined component of the subject total.
- Practicals require both scheduling (lab sessions) and assessment recording.

### 2.7 Promotion rules (First → Second PUC)

Promotion and eligibility intersect:

- Subject-wise attendance eligibility impacts exam eligibility.
- Pass/fail and “allowed to proceed” rules depend on board guidelines and college policy (supplementary attempts).

System requirements:

- explicit “program progression” state machine
- proof-ready audit trail (attendance shortfall notices, eligibility decisions, attempt histories)

---

## 3) Gap analysis (module-by-module, cascading impacts)

This section is intentionally blunt: it identifies what breaks, why it breaks, and what has to change to become compliant.

### 3.1 Academics module gaps

#### What you have (as-is)

- Streams exist (`streams`, `stream_subjects`)
- Subjects exist (`subjects`)
- Classes exist (`classes`)
- A class-subject mapping exists (`class_subjects`) with optional `stream_id` and `is_elective`
- Exam planning foundations exist:
  - `exam_types` now includes (in ORM): `code`, `weightage`, `term_number`, `sequence_order`, `assessment_category`
  - `subject_exam_components` + `marks.component_id` support component marks
  - `exam_subject_scope` exists to precompute expected subjects for exam marks entry

#### What breaks for PUC

- **No representation of combination choice at student level**
  - There is no `student_subjects`, `student_combination`, or “subject enrollment” table.

- **`class_subjects` cannot represent that students in the same class have different optionals**
  - A class can only “have” a subject once; you can flag `is_elective`, but you cannot say *which students* take it.

- **Second language grouping cannot be represented**
  - Language subject enrollment is per student; current model assigns subject to class.

#### Resulting failure modes

- Marks entry sheets cannot be generated correctly for a mixed-combination class:
  - the system will either show a subject for all students (wrong) or omit for some (also wrong).

- Report cards / marksheets will compute totals incorrectly if “missing subject marks” are treated as absent or zero.

### 3.2 Database gaps and incorrect relationships (for PUC)

#### Missing entities

- **Combinations**: `combinations`, `combination_subjects`
- **Student-to-subject enrollment**: `student_subjects` (or equivalent)
- **Subject offering / group concept** (who studies together, taught by whom)
- **Subject-wise attendance**: `subject_attendance` and “instructional sessions”
- **Board exam attempt model**: `board_exam_attempts` + attempt components
- **Internal assessment ledger**: `internal_assessments` (per student per subject per year/term)
- **Practical compliance**: `practical_records` (record book, experiments, attendance, marks)

#### Wrong/insufficient normalization (relative to PUC)

- `student_attendance` is per class per day; PUC compliance is per subject session.
- `timetable` anchors to class; PUC delivery often anchors to groups (language group, optional group, lab batch).

### 3.3 Attendance gaps (critical)

#### Current DB reality

- `student_attendance` exists and is partitioned by date (good scaling choice), but its columns are:
  - `(school_id, student_id, class_id, date, status, late_minutes, ...)`
  - no subject_id, no period/session reference, no theory/practical distinction

#### Why this is invalid for PUC

- PUC eligibility is **per subject**, not per class-day.
- Even if you derive subject attendance from timetable, the current attendance record is too coarse:
  - a student can be present for the day but miss a specific lab session; compliance requires that missing session to affect subject attendance.

#### Required model capability

- Attendance must be captured against a **session of instruction** (a timetable occurrence).
- Each session must be associated with:
  - subject
  - teacher
  - group of enrolled students (not just class)
  - session type (theory/practical/tutorial)

### 3.4 Exams gaps (board attempts, IA, best-of)

#### Current reality

- Exams are configured as generic events.
- Marks are stored per exam, per subject, per student, optionally with components.

#### Why this is insufficient for PUC

- “Exam 1/Exam 2/Exam 3” are not just different `exam_types`; they are *attempts* of the same board paper, with best-of logic.
- IA is a **subject component** that is not always an “exam event”; it is an accumulating ledger with board-aligned caps and auditability.

#### Missing workflows

- Attempt registration / eligibility gating
- Best-of attempt selection rules (per subject, with pass criteria)
- Integration of IA + practical into final subject total for mark card

### 3.5 Timetable gaps

#### Current reality

`timetable` is class-based:

- `(class_id, period_id, day_of_week, subject_id, teacher_id)`

#### Why class-based scheduling fails for PUC

PUC scheduling is often:

- language groups across sections (e.g., 1PUC-A + 1PUC-B Kannada group together)
- lab batches splitting one combination (e.g., PCMB biology practical batch A/B)
- optional groups that don’t map 1:1 to section

You need scheduling by **teaching group**, not just class.

### 3.6 Fees gaps (class-based fee assignment is insufficient)

#### Current reality

Fees are assigned via class:

- `class_fee_structure (class_id → template_id)`

#### Why this fails for PUC

PUC has:

- combination-dependent fee slabs (Science vs Commerce, lab-intensive optionals)
- optional add-ons (coaching/test-series, lab materials, exam fees)
- second-year variations (2nd PUC board fees, practical exam fees, etc.)

The fee assignment needs at minimum:

- combination-level base template assignment (or “program-year + combination”)
- subject/lab-based surcharges (optional)

---

## 4) Required data model redesign (production-ready target schema)

This redesign is intentionally “minimum viable compliant” while remaining consistent with your current architecture (multi-tenant, explicit `school_id`, repositories/services layering, and existing academic engine objects).

### 4.1 Design principles (target)

- **Keep existing school (K–10) model stable**
  - do not break `classes`, `class_subjects`, `student_attendance`, `timetable`, `exams`, `marks` for current schools.

- **Add a PUC-capable layer that can also generalize schools**
  - introduce “subject offerings / teaching groups” as a new abstraction
  - implement PUC features on top of offerings

- **Preserve tenant isolation**
  - every new table includes `school_id` and is constrained accordingly.

### 4.2 New core concepts

#### Concept 1: Combination

Model sanctioned PUC combinations under a stream.

#### Concept 2: Student subject enrollment

Explicitly store which subjects each student is enrolled in (Part I + Part II).

#### Concept 3: Subject offering (teaching group)

Represent “this subject is taught to this group of students by this teacher(s) in this academic year”.

This is the pivot that fixes:

- timetable (schedule offerings)
- attendance (mark attendance per offering session)
- exams (mark scope per offering, not per class)

### 4.3 Proposed tables (required + supporting)

The user-requested tables are included, plus a small set of supporting tables needed for correctness.

#### A) `streams` (existing, keep)

Use `streams` as “Science / Commerce / Arts”. Keep `stream_subjects` for allowed subjects in stream.

#### B) `combinations` (new)

```
combinations
-----------
id (PK)
school_id (FK → schools)
academic_year_id (FK → academic_years)   -- optional but recommended (board changes over time)
stream_id (FK → streams)
code (e.g. 'PCMB', 'PCMC', 'CEBA')
name (human label)
is_active
created_at, updated_at

UNIQUE(school_id, academic_year_id, code)
```

Why year-scoped: PUC sanctioned combos and subject codes can change; storing by year avoids retroactive drift.

#### C) `combination_subjects` (new)

Maps each combination to its subjects and board role.

```
combination_subjects
-------------------
id (PK)
school_id
combination_id (FK → combinations)
subject_id (FK → subjects)
part (ENUM: 'part_1', 'part_2')
subject_role (ENUM: 'language_1', 'language_2', 'optional')
is_practical (bool)
theory_max_marks (numeric)      -- board-defined
practical_max_marks (numeric)   -- null if not practical
ia_max_marks (numeric)          -- internal assessment cap
display_order (smallint)
is_active

UNIQUE(combination_id, subject_id, subject_role)
CHECK(part/role consistency)
```

Important: For languages, you may not want to hardcode “English is mandatory” at DB level; allow configuration, but enforce at service layer.

#### D) `student_subjects` (new, required)

The student’s actual subject enrollment for the year.

```
student_subjects
----------------
id (PK)
school_id
academic_year_id
student_id (FK → students)
subject_id (FK → subjects)
combination_id (FK → combinations)          -- nullable for non-PUC / school
subject_role (language_1/language_2/optional)
is_practical (bool)                         -- cached from combination_subjects or subject master
enrolled_on
left_on (nullable)
is_active

UNIQUE(school_id, academic_year_id, student_id, subject_id)
INDEX(school_id, academic_year_id, subject_id)
```

This is the foundational table for:

- who receives which marks
- which attendance is required
- eligibility computation

#### E) Subject offering layer (supporting, but architecturally mandatory)

Even though not listed in your “must include tables”, without it you will re-create brittle hacks.

##### `subject_offerings` (new)

```
subject_offerings
-----------------
id (PK)
school_id
academic_year_id
subject_id
offering_type (ENUM: 'class_offering', 'language_group', 'optional_group', 'lab_batch')
primary_teacher_id (FK → teachers)
secondary_teacher_ids (int[] or join table)
home_class_id (FK → classes, nullable)      -- for class-based offerings
stream_id (nullable)
combination_id (nullable)
metadata jsonb
is_active

INDEX(school_id, academic_year_id, subject_id)
```

##### `offering_students` (new)

```
offering_students
-----------------
offering_id (FK → subject_offerings)
student_id (FK → students)
school_id
academic_year_id
joined_on
left_on
is_active

PK(offering_id, student_id)
INDEX(student_id, academic_year_id)
```

This supports:

- language groups spanning sections
- lab batches splitting a class
- combination groups independent of class sections

#### F) Subject-wise attendance (required)

##### `instructional_sessions` (supporting)

Represents one scheduled delivered session (period occurrence).

```
instructional_sessions
----------------------
id (PK)
school_id
academic_year_id
date
period_id (FK → class_periods)
offering_id (FK → subject_offerings)
session_kind (ENUM: 'theory', 'practical', 'tutorial', 'revision')
teacher_id (FK → teachers)
room_id (optional)
status (scheduled/conducted/cancelled)

UNIQUE(offering_id, date, period_id)
INDEX(school_id, academic_year_id, date)
```

##### `subject_attendance` (new, required)

Records attendance for a student for a specific instructional session.

```
subject_attendance
------------------
id (PK)
school_id
academic_year_id
student_id
offering_id
session_id (FK → instructional_sessions)
status (ENUM: present/absent/late/excused)
late_minutes
marked_by (user_id)
marked_at
remarks

UNIQUE(session_id, student_id)
INDEX(student_id, subject_id?, date)     -- via join offering→subject
```

This is what makes “75% per subject” computable and auditable.

#### G) Internal assessments (required)

PUC IA is best modeled as a ledger with board caps.

##### `internal_assessments` (new, required)

```
internal_assessments
--------------------
id (PK)
school_id
academic_year_id
student_id
subject_id
component (ENUM: unit_test, assignment, project, viva, record_work, other)
max_marks
marks_obtained
assessment_date
entered_by
remarks

INDEX(school_id, academic_year_id, student_id, subject_id)
```

You can either:

- aggregate this into a computed IA total per subject, or
- also store a denormalized `student_subject_totals.ia_total` for performance (optional).

#### H) Board exam attempts (required)

##### `board_exam_attempts` (new, required)

Each record is “attempt for this student for this board paper/subject”.

```
board_exam_attempts
-------------------
id (PK)
school_id
academic_year_id
student_id
subject_id
attempt_no (smallint)            -- 1/2/3
exam_session (ENUM: exam_1, exam_2, exam_3)  -- optional alias
theory_marks
practical_marks
ia_marks_snapshot                -- IA locked-in at board submission time
total_marks
result_status (pass/fail/absent/withheld)
best_of_flag (bool)              -- computed/maintained by service
published_at
source (manual/import)
metadata jsonb

UNIQUE(school_id, academic_year_id, student_id, subject_id, attempt_no)
INDEX(school_id, academic_year_id, subject_id, attempt_no)
```

Best-of logic is computed per student+subject:

```
best_attempt = argmax(total_marks) among eligible attempts (subject to absence/withheld rules)
```

#### I) Practical/lab records (required)

##### `practical_records` (new, required)

Records lab compliance and practical evaluation artifacts.

```
practical_records
-----------------
id (PK)
school_id
academic_year_id
student_id
subject_id
lab_batch_code (optional)
record_book_submitted (bool)
experiments_required (int)
experiments_completed (int)
viva_marks (numeric, nullable)
practical_marks (numeric, nullable)
external_examiner (bool)
remarks
updated_by
updated_at

INDEX(school_id, academic_year_id, student_id, subject_id)
```

### 4.4 How this schema supports BOTH school model and PUC model

#### School (K–10) mode

- Generate one `subject_offering` per `class_subjects` row:
  - `offering_type = class_offering`
  - `home_class_id = classes.class_id`
  - `offering_students` = all students whose current_class_id is that class
- Timetable sessions create `instructional_sessions` for those offerings.
- Attendance uses `subject_attendance`, but you can optionally continue using daily `student_attendance` for legacy screens.

#### PUC mode

- Create:
  - language offerings: one per language group
  - optional offerings: one per combination + subject (or further split into lab batches)
- Populate `offering_students` from `student_subjects`.
- Schedule `instructional_sessions` against offerings, not classes.
- Attendance eligibility and exam scopes derive from `student_subjects` + offerings.

---

## 5) Migration strategy (support School + PUC safely, no production breakage)

### 5.1 Strategy goals

- Do not break existing school deployments.
- Introduce PUC as an additive capability.
- Allow gradual rollout per school.

### 5.2 Migration phases (recommended)

#### Phase M0 — Schema-additive release

- Add new PUC tables (combinations, student_subjects, offerings, sessions, subject_attendance, internal_assessments, board_exam_attempts, practical_records)
- No behavioral change to existing endpoints.

#### Phase M1 — Backfill “offerings” for existing school data

- For each `class_subjects` row, create a `subject_offering`.
- Populate `offering_students` from current class rosters (via `students.current_class_id` or class_history for the year).
- Start generating `instructional_sessions` from existing timetable (optional in this phase).

#### Phase M2 — Dual-write attendance (transitional)

- Keep daily `student_attendance` operational.
- Add subject attendance marking for schools that opt-in:
  - attendance UI writes `subject_attendance`
  - optionally derive a daily summary row into `student_attendance` for backward compatible dashboards (computed).

#### Phase M3 — PUC onboarding enablement

- Create PUC combinations for a college:
  - `streams` already exist → create combinations under streams
  - create `combination_subjects` with board caps and practical flags
- At admission / enrollment:
  - set student’s combination
  - generate `student_subjects`
  - assign to offerings (language group + optionals + labs)

#### Phase M4 — Switch exam scoping to offerings (PUC only first)

- For PUC schools only:
  - exam creation produces scopes per offering
  - marks entry sheets list only students enrolled in that offering

### 5.3 Key safety mechanisms

- **Feature flag / module enablement**:
  - Introduce “PUC mode” as a module/flag at school level.

- **Strict isolation**:
  - all new tables require `school_id`; enforce `school_id` joins in every repo query.

- **No retroactive data mutation**:
  - backfills should be idempotent and append-only where possible.

---

## 6) Backend changes required (FastAPI + SQLAlchemy; no implementation yet)

This section lists *what must be added/changed* in code structure, consistent with your existing pattern:

```
Routes → Services → Repositories → DB
```

### 6.1 New models to add (ORM)

Add SQLAlchemy models under a new module vertical (recommended):

- `app/modules/puc/models/` (or within academic with a `puc/` subpackage if you prefer fewer modules)

Models to implement:

- `Combination`
- `CombinationSubject`
- `StudentSubject`
- `SubjectOffering`
- `OfferingStudent`
- `InstructionalSession`
- `SubjectAttendance`
- `InternalAssessment`
- `BoardExamAttempt`
- `PracticalRecord`

### 6.2 Repository layer changes

New repositories (school-scoped queries always include `school_id`):

- `CombinationRepository`
- `StudentSubjectRepository`
- `SubjectOfferingRepository`
- `SubjectAttendanceRepository`
- `InternalAssessmentRepository`
- `BoardExamAttemptRepository`
- `PracticalRecordRepository`

Cross-cutting repository methods required:

- Resolve student’s enrolled subjects for a year
- Resolve offering roster
- Compute attendance aggregates efficiently (see performance section)

### 6.3 Service layer redesign

The PUC upgrade introduces new business invariants that must live in services (not routes, not repositories):

- **Combination validation**: only sanctioned combinations; enforce Part I + Part II structure.
- **Student subject enrollment integrity**: a student must have exactly:
  - Part I: language_1 + language_2
  - Part II: 4 optionals (or per sanctioned rule)
- **Offering membership**: offering roster must equal the set of students enrolled in that subject (for that year).
- **Eligibility**: attendance thresholds per subject (and theory/practical split) gate board exam attempt registration.
- **Best-of attempts**: compute and persist “best attempt” per student per subject per year.

Recommended service classes:

- `CombinationService`
  - create/update combos; enforce uniqueness; lock combos by academic year if required
  - generate canonical combination templates (PCMB/PCMC/CEBA/…) per college

- `StudentSubjectEnrollmentService`
  - assign combination + second language
  - write `student_subjects`
  - emit offering assignment operations (idempotent)

- `OfferingService`
  - create offerings for:
    - class offerings (for schools)
    - language groups
    - optional groups
    - lab batches
  - maintain `offering_students` membership as students join/leave/change combos

- `InstructionalSessionService`
  - generate sessions from timetable definitions (offering-based timetable)
  - support ad-hoc extra classes / remedial sessions (common in PUC)

- `SubjectAttendanceService`
  - mark attendance per session
  - compute aggregates: conducted_sessions, attended_sessions, percentage
  - produce eligibility reports and deficiency notices

- `InternalAssessmentService`
  - write IA ledger entries; compute current IA total per subject and cap at board max
  - “freeze IA” snapshot at board submission time per attempt

- `BoardExamService`
  - register attempts (Exam 1/2/3) with eligibility checks
  - import results
  - compute best-of per subject and overall status

- `PracticalComplianceService`
  - track record book + experiments + lab attendance + practical marks
  - generate board compliance reports (subject-wise)

### 6.4 API contract changes (what endpoints must exist)

Keep existing school APIs; add PUC APIs under a new router namespace (recommended):

- `/api/v1/puc/...`

Minimum endpoint set (admin/staff/teacher scoped):

#### Combinations

- `GET /puc/combinations?academic_year_id=&stream_id=`
- `POST /puc/combinations`
- `PATCH /puc/combinations/{id}`
- `GET /puc/combinations/{id}/subjects`
- `PUT /puc/combinations/{id}/subjects` (replace set with board-capped definitions)

#### Student enrollment into combination

- `POST /puc/students/{student_id}/enroll`
  - body: `{ academic_year_id, combination_id, language_2_subject_id }`
  - effect: upsert `student_subjects` + assign to offerings

- `GET /puc/students/{student_id}/subjects?academic_year_id=`

#### Offerings and groups

- `GET /puc/offerings?academic_year_id=&subject_id=&combination_id=`
- `GET /puc/offerings/{offering_id}/students`
- `POST /puc/offerings/{offering_id}/students` (rare/manual override)

#### Timetable (offering-based)

- `POST /puc/timetable/sessions/generate` (generate sessions for a date range)
- `GET /puc/timetable/day?date=`

#### Subject-wise attendance

- `POST /puc/attendance/sessions/{session_id}/mark`
- `GET /puc/attendance/student/{student_id}/summary?academic_year_id=`
- `GET /puc/attendance/eligibility/defaulters?academic_year_id=&threshold=75`

#### Internal assessment + practicals

- `POST /puc/ia/entries` (ledger entry)
- `GET /puc/ia/student/{student_id}?academic_year_id=&subject_id=`
- `POST /puc/practicals/records` / `PATCH /puc/practicals/records/{id}`

#### Board attempts

- `POST /puc/board/attempts/register`
- `POST /puc/board/attempts/import` (CSV/import job)
- `GET /puc/board/attempts/student/{student_id}?academic_year_id=`
- `GET /puc/board/best-of/student/{student_id}?academic_year_id=`

### 6.5 Validation logic (non-negotiable, service-layer)

You must enforce:

- **Combination correctness**
  - disallow invalid subject mixes (e.g., Biology + Electronics if not sanctioned by that college’s combo catalog)

- **Subject enrollment completeness**
  - exactly 6 subjects (2 languages + 4 optionals), unless a sanctioned exception exists

- **Attendance eligibility**
  - computed per subject with transparent audit:
    - conducted sessions
    - excused sessions (optional policy)
    - attended sessions
    - final percentage

- **Theory vs practical split**
  - for practical subjects, compute separate percentages:
    - theory_eligibility_percentage
    - practical_eligibility_percentage

- **Attempt constraints**
  - attempt numbers monotonic; cannot register attempt 2 without attempt 1 unless policy allows
  - cannot import a board result for an unregistered attempt unless “import-only mode” is enabled

---

## 7) Performance & scalability considerations

Subject-level attendance and offering-based scheduling increases cardinality dramatically.

### 7.1 Expected volume change

Assume a mid-size PUC college:

- 2 years × 600 students/year = 1200 students
- 6 subjects/student ⇒ 7200 student-subject enrollments
- ~220 working days/year
- ~6 periods/day average

If you record attendance per session:

- sessions/day: approx (offerings scheduled) ~ 200–400 depending on batching
- subject_attendance rows/day: sessions × avg roster size
  - easily 10k–30k rows/day
  - 2-year retention can reach tens of millions

This is feasible on Postgres, but only with:

- partitioning (by date, like your existing `student_attendance`)
- correct composite indexes
- careful query patterns

### 7.2 Partitioning strategy

You already partition `student_attendance` monthly by date. Mirror that approach:

- Partition `instructional_sessions` and/or `subject_attendance` by `date` monthly.
- Keep parent tables as query entrypoints; partitions are internal.

### 7.3 Indexing strategy (minimum)

For `subject_attendance`:

- `UNIQUE(session_id, student_id)` (dedupe)
- `INDEX(school_id, academic_year_id, student_id)`
- `INDEX(school_id, academic_year_id, offering_id, session_id)`
- Optional: materialized rollups for dashboards (see below)

For `instructional_sessions`:

- `UNIQUE(offering_id, date, period_id)`
- `INDEX(school_id, academic_year_id, date)`
- `INDEX(offering_id, date)`

For `student_subjects`:

- `UNIQUE(school_id, academic_year_id, student_id, subject_id)`
- `INDEX(school_id, academic_year_id, subject_id)`

For `board_exam_attempts`:

- `UNIQUE(school_id, academic_year_id, student_id, subject_id, attempt_no)`
- `INDEX(school_id, academic_year_id, subject_id, attempt_no)`

### 7.4 Rollups and read models

Avoid computing eligibility by scanning raw attendance every time.

Add rollup tables/materialized views (optional but recommended):

- `student_subject_attendance_summary`
  - `(student_id, academic_year_id, subject_id, conducted_count, attended_count, pct_theory, pct_practical, last_updated_at)`

Update strategy:

- event-driven update on each attendance mark (service layer) OR
- periodic recomputation job (worker) + cache

### 7.5 Query complexity changes

Current class-centric queries are shallow:

- “students of class” + “marks for exam” + “attendance for date”

PUC queries become graph-like:

- student → subjects → offerings → sessions → attendance
- student → subjects → IA ledger → capped total
- student → subject → board attempts → best-of

To keep latency low:

- design APIs around “student marksheet summary” and “eligibility summary”
- precompute where possible

---

## 8) Cloud & infra implications (Cloudflare/R2, Supabase/Postgres, Redis, realtime)

### 8.1 API load

Subject attendance increases:

- write load (attendance marking)
- read load (dashboards, eligibility reports, parent notifications)

Mitigations:

- batch endpoints (mark attendance for an entire offering session in one request)
- Redis caching for:
  - student subject list
  - offering rosters
  - computed eligibility summaries

### 8.2 Realtime attendance tracking

If you add realtime attendance (teacher marks live in class):

- use “session_id” as the realtime channel key
- push incremental updates to clients

### 8.3 Background jobs / workers

You already have workers (partition maintenance, report generation).

New worker responsibilities:

- monthly partition creation for `subject_attendance` / `instructional_sessions`
- nightly rollup recomputation (eligibility, IA totals)
- board result import pipeline (CSV ingest + validation + best-of recompute)

### 8.4 Storage (R2)

PUC produces additional artifacts:

- practical record scans, board hall ticket PDFs, result imports, mark card PDFs

Store as documents in R2 and reference from:

- `student_documents` (existing) or new PUC document types

### 8.5 Architectural risks (explicit)

- **Risk R1: Dual attendance sources drift**
  - If you keep `student_attendance` and introduce `subject_attendance`, they can contradict.
  - Mitigation: declare one source-of-truth per school mode; derive the other.

- **Risk R2: Offering explosion and admin UX complexity**
  - Without good defaults and bulk operations, staff will drown in managing offerings.
  - Mitigation: deterministic generation from combinations + class rosters + language choices.

- **Risk R3: Best-of attempt logic becomes policy landmine**
  - Board rules + college policy variations can change.
  - Mitigation: version policy per academic_year, store snapshots per attempt.

- **Risk R4: Performance regression**
  - Naive joins across sessions/attendance will be slow at scale.
  - Mitigation: rollups + partitions + careful indexes + caching.

- **Risk R5: Compliance disputes**
  - Students/parents may dispute attendance/marks.
  - Mitigation: immutable audit trail for each attendance mark and IA entry, including who marked and when.

---

## 9) Final recommendation: extension vs partial rewrite

### 9.1 What can be extended safely

- Multi-tenant foundation, RBAC, module guards
- Student management core (student identity, class history, documents)
- Finance engine core (invoices/payments/discounts) — with new assignment rules
- Academic engine components for marks:
  - subject exam components
  - component-level marks
  - report-card aggregation patterns (already trending toward “engine” not CRUD)

### 9.2 What requires a partial rewrite (architectural pivot)

To support PUC correctly, you must pivot these from “class-centric” to “offering-centric”:

- Timetable (schedule offerings, not classes)
- Attendance (mark sessions per offering, not per class-day)
- Exam scoping (mark only for enrolled students per offering/subject)
- Fee assignment (combination-driven base templates + add-ons)

### 9.3 Clear verdict

**Do a partial rewrite focused on academic delivery primitives** by introducing:

- `student_subjects`
- `subject_offerings` + `offering_students`
- `instructional_sessions` + `subject_attendance`
- `board_exam_attempts` + IA/practical records

This is the smallest change that makes the platform PUC-compliant while preserving your existing architecture and investments.


