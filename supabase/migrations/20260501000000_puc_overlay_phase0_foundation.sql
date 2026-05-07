-- ============================================================================
-- Migration: PUC Overlay — Phase M0 Foundation
-- File:      20260501000000_puc_overlay_phase0_foundation.sql
-- Created:   2026-05-01
-- Revised:   2026-05-01 (surgical fixes applied — see CHANGE LOG below)
--
-- CHANGE LOG (fixes applied to original):
-- ─────────────────────────────────────────────────────────────────────────
-- FIX 1 — SECTION 0:  Removed puc_ia_component ENUM entirely.
--                     IA components are now fully dynamic via VARCHAR(50)
--                     component_key in both puc_internal_assessments and
--                     puc_ia_config. puc_ia_config is the sole source of truth.
--
-- FIX 2 — SECTION 4:  puc_subject_offerings: added group_name VARCHAR(100)
--                     and group_code VARCHAR(50) to support named batches
--                     (e.g. "Physics Batch 1", "Sanskrit A").
--
-- FIX 3 — SECTION 5:  puc_offering_students: added subject_id INTEGER and
--                     academic_year_id INTEGER (with FKs) and a UNIQUE
--                     constraint on (student_id, subject_id, academic_year_id)
--                     to prevent a student belonging to multiple offerings of
--                     the same subject in the same year (Option A).
--
-- FIX 4 — SECTION 8:  puc_subject_attendance: added cascade_source VARCHAR(50)
--                     column (populated when is_cascade = TRUE to trace the
--                     origin of auto-filled rows). Also added explicit comment
--                     documenting the UNIQUE(session_id, student_id) constraint
--                     behaviour on partitioned tables.
--
-- FIX 5 — SECTION 9:  puc_internal_assessments:
--                     • Removed is_frozen BOOLEAN (hard freeze removed).
--                     • Removed component_type puc_ia_component (enum removed).
--                     • Added component_key VARCHAR(50) NOT NULL — references
--                       puc_ia_config.component_key logically (no FK; enforced
--                       at service layer to allow flexibility).
--                     • Added is_locked BOOLEAN DEFAULT FALSE (soft advisory lock;
--                       no DB-level write-block — service layer respects it).
--                     • Added last_modified_by UUID REFERENCES profiles(user_id).
--                     • Added change_log JSONB for audit trail of edits.
--                     • Updated UNIQUE constraint to use component_key.
--
-- FIX 6 — SECTION 13: puc_ia_config:
--                     • Removed component_type puc_ia_component (enum removed).
--                     • Added component_key VARCHAR(50) NOT NULL — the school-
--                       defined key (e.g. 'unit_test_1', 'viva', 'record_book').
--                     • Added weightage NUMERIC(5,2) NOT NULL to support
--                       weighted scaling of IA components to the 20-mark cap.
--                     • Updated UNIQUE constraint to use component_key.
-- ─────────────────────────────────────────────────────────────────────────
--
-- WHAT THIS DOES:
--   Introduces the Karnataka PUC (11th & 12th) academic module as a
--   fully isolated overlay on top of the existing K–10 class-centric ERP.
--
--   Tables created (all prefixed puc_):
--     1.  puc_combinations              — sanctioned subject combinations (PCMB, CEBA…)
--     2.  puc_combination_subjects      — subjects + board roles per combination
--     3.  puc_student_subjects          — per-student subject enrollment
--     4.  puc_subject_offerings         — teaching group (teacher × subject × year)
--     5.  puc_offering_students         — roster for each offering
--     6.  puc_schedule                  — manually-entered weekly schedule (NO solver)
--     7.  puc_instructional_sessions    — concrete per-date session records
--     8.  puc_subject_attendance        — per-session attendance (RANGE partitioned)
--       └─ puc_subject_attendance_2026_01 … _12 + 2027_01 … _12 monthly partitions
--     9.  puc_internal_assessments      — IA ledger (dynamic component_key; soft lock)
--     10. puc_practical_records         — lab experiment compliance records
--     11. puc_board_exam_attempts       — board exam results (up to 3 attempts)
--     12. puc_eligibility_snapshots     — frozen eligibility at registration time
--     13. puc_ia_config                 — dynamic IA component config (source of truth)
--
-- NON-BREAKING GUARANTEES:
--   • Zero modifications to any existing table
--   • Timetable solver reads: classes, class_subjects, teacher_subjects — untouched
--   • Timetable solver writes: timetable_* tables — untouched
--   • student_attendance (K–10 daily) — untouched
--   • PUC subjects live in existing `subjects` table (read-only ref)
--   • PUC sections use existing `classes` rows with grade_level 11/12 (read-only ref)
--
-- ISOLATION MECHANISM:
--   schools.configuration JSONB gets institution_type flag at app layer.
--   All PUC endpoints are guarded by require_module('puc').
--   No PUC table has any FK into timetable_* tables.
--
-- SAFE TO RE-RUN:  Yes (CREATE TABLE IF NOT EXISTS + IF NOT EXISTS indexes)
-- TRANSACTION:     Yes
-- DEPENDS ON:      base schema (schools, academic_years, students, subjects,
--                               teachers, classes, profiles, streams, modules)
-- ============================================================================

BEGIN;

-- ============================================================================
-- SECTION 0 — ENUM TYPES
-- Only create if they don't already exist.
--
-- FIX 1: puc_ia_component ENUM has been removed entirely.
--        IA components are now dynamic strings (VARCHAR(50) component_key)
--        configured in puc_ia_config. This makes IA structure fully
--        school-configurable without requiring a migration for each new
--        component type. puc_ia_config is the sole source of truth.
-- ============================================================================

DO $$ BEGIN
    CREATE TYPE public.puc_part_type AS ENUM ('part_i', 'part_ii');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE public.puc_subject_role AS ENUM (
        'language_1', 'language_2',
        'optional_1', 'optional_2', 'optional_3', 'optional_4'
    );
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE public.puc_offering_type AS ENUM ('theory', 'practical', 'lab_batch');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE public.puc_session_type AS ENUM ('theory', 'practical', 'tutorial');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

DO $$ BEGIN
    CREATE TYPE public.puc_attendance_status AS ENUM ('present', 'absent', 'late', 'excused');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- NOTE: puc_ia_component ENUM intentionally NOT created.
--       Component names are free-form VARCHAR(50) keys stored in puc_ia_config.
--       Examples: 'unit_test_1', 'unit_test_2', 'assignment', 'viva', 'record_book'.
--       Schools define their own component keys — no enum migration needed.

DO $$ BEGIN
    CREATE TYPE public.puc_examiner_type AS ENUM ('internal', 'external');
EXCEPTION WHEN duplicate_object THEN NULL; END $$;

-- ============================================================================
-- SECTION 1 — puc_combinations
--
-- Purpose: Master catalog of sanctioned PUC subject combinations per school
--          per academic year.  e.g. PCMB, PCMC, CEBA.
--
-- Key design decisions:
--   • Year-scoped so board can change sanctions year-to-year
--   • stream_id refs existing streams table (Science / Commerce / Arts)
--   • UNIQUE on (school_id, academic_year_id, code) prevents duplicates
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.puc_combinations (
    id               SERIAL          PRIMARY KEY,
    school_id        INTEGER         NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    academic_year_id INTEGER         NOT NULL
                     REFERENCES public.academic_years(id) ON DELETE CASCADE,
    stream_id        INTEGER         NOT NULL
                     REFERENCES public.streams(id) ON DELETE RESTRICT,
    code             VARCHAR(10)     NOT NULL,
    -- e.g. 'PCMB', 'CEBA', 'HEP'
    name             VARCHAR(100)    NOT NULL,
    -- human-readable: 'Physics Chemistry Math Biology'
    is_sanctioned    BOOLEAN         NOT NULL DEFAULT TRUE,
    -- approved by PUE board
    max_students     INTEGER,
    is_active        BOOLEAN         NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_puc_combination_code
        UNIQUE (school_id, academic_year_id, code)
);

COMMENT ON TABLE public.puc_combinations IS
'Sanctioned PUC subject combinations per school per academic year.
Each combination defines a fixed Part I (languages) + Part II (optionals) subject set.
Examples: PCMB (Science), CEBA (Commerce), HEP (Arts).
Year-scoped so board changes do not retroactively alter past records.';

CREATE INDEX IF NOT EXISTS idx_puc_comb_school_year
    ON public.puc_combinations (school_id, academic_year_id);

CREATE INDEX IF NOT EXISTS idx_puc_comb_stream
    ON public.puc_combinations (stream_id);

-- ============================================================================
-- SECTION 2 — puc_combination_subjects
--
-- Purpose: Maps each combination to its 6 subjects with board-defined roles
--          and mark caps (theory_max, practical_max, ia_max).
--
-- Key design decisions:
--   • subject_role ENUM enforces exactly 2 languages + 4 optionals at service layer
--   • has_practical drives whether practical_max is relevant
--   • periods_per_week is scheduling metadata used by the manual PUC schedule, NOT solver
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.puc_combination_subjects (
    id                   SERIAL              PRIMARY KEY,
    combination_id       INTEGER             NOT NULL
                         REFERENCES public.puc_combinations(id) ON DELETE CASCADE,
    subject_id           INTEGER             NOT NULL
                         REFERENCES public.subjects(subject_id) ON DELETE RESTRICT,
    part                 public.puc_part_type    NOT NULL,
    subject_role         public.puc_subject_role NOT NULL,
    has_practical        BOOLEAN             NOT NULL DEFAULT FALSE,
    theory_max_marks     NUMERIC(5,2)        NOT NULL DEFAULT 70,
    practical_max_marks  NUMERIC(5,2),
    -- NULL when has_practical = false
    ia_max_marks         NUMERIC(5,2)        NOT NULL DEFAULT 20,
    periods_per_week     SMALLINT            NOT NULL DEFAULT 5,
    -- informational for schedule planning only
    created_at           TIMESTAMPTZ         NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_puc_combo_subject_role
        UNIQUE (combination_id, subject_role),
    -- A role can map to only one subject per combination
    CONSTRAINT uq_puc_combo_subject
        UNIQUE (combination_id, subject_id),
    -- A subject cannot appear twice in same combination
    CONSTRAINT chk_puc_cs_theory_marks
        CHECK (theory_max_marks > 0),
    CONSTRAINT chk_puc_cs_practical_marks
        CHECK (practical_max_marks IS NULL OR practical_max_marks > 0),
    CONSTRAINT chk_puc_cs_ia_marks
        CHECK (ia_max_marks >= 0),
    CONSTRAINT chk_puc_cs_practical_role
        CHECK (
            (has_practical = TRUE AND practical_max_marks IS NOT NULL)
            OR (has_practical = FALSE AND practical_max_marks IS NULL)
        )
);

COMMENT ON TABLE public.puc_combination_subjects IS
'Defines which subjects belong to each PUC combination, their board-mandated part
(Part I = languages, Part II = optionals), role slot, and mark caps.
Service layer enforces: exactly 1 language_1 + 1 language_2 + 4 optionals per combination.
theory_max + practical_max + ia_max = total marks for that subject in the combination.';

CREATE INDEX IF NOT EXISTS idx_puc_cs_combo
    ON public.puc_combination_subjects (combination_id);

CREATE INDEX IF NOT EXISTS idx_puc_cs_subject
    ON public.puc_combination_subjects (subject_id);

-- ============================================================================
-- SECTION 3 — puc_student_subjects
--
-- Purpose: The per-student subject enrollment record for an academic year.
--          This is the foundational table — everything else (attendance,
--          IA, exams) is scoped to a student-subject-year tuple.
--
-- Key design decisions:
--   • UNIQUE on (school_id, student_id, academic_year_id, subject_id)
--     enforces a student cannot enroll in the same subject twice in a year
--   • combination_id is denormalized for query convenience — the
--     canonical truth is in puc_combination_subjects
--   • is_active allows soft-withdrawal without data loss
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.puc_student_subjects (
    id               BIGSERIAL       PRIMARY KEY,
    school_id        INTEGER         NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    student_id       INTEGER         NOT NULL
                     REFERENCES public.students(student_id) ON DELETE CASCADE,
    academic_year_id INTEGER         NOT NULL
                     REFERENCES public.academic_years(id) ON DELETE CASCADE,
    combination_id   INTEGER         NOT NULL
                     REFERENCES public.puc_combinations(id) ON DELETE RESTRICT,
    subject_id       INTEGER         NOT NULL
                     REFERENCES public.subjects(subject_id) ON DELETE RESTRICT,
    subject_role     public.puc_subject_role NOT NULL,
    is_active        BOOLEAN         NOT NULL DEFAULT TRUE,
    enrolled_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    withdrawn_at     TIMESTAMPTZ,
    -- set when is_active flipped to false

    CONSTRAINT uq_puc_student_subject_year
        UNIQUE (school_id, student_id, academic_year_id, subject_id)
    -- a student cannot have the same subject twice in one year
);

COMMENT ON TABLE public.puc_student_subjects IS
'Per-student subject enrollment for a PUC academic year.
One row per student per subject (6 rows per fully-enrolled PUC student).
This is the source-of-truth for attendance scope, IA scope, and exam scope.
K–10 students are NEVER present in this table — no overlap with class_subjects.
The timetable solver never reads this table.';

CREATE INDEX IF NOT EXISTS idx_puc_ss_student_year
    ON public.puc_student_subjects (student_id, academic_year_id);

CREATE INDEX IF NOT EXISTS idx_puc_ss_school_year_combo
    ON public.puc_student_subjects (school_id, academic_year_id, combination_id);

CREATE INDEX IF NOT EXISTS idx_puc_ss_subject_year
    ON public.puc_student_subjects (school_id, academic_year_id, subject_id);

-- ============================================================================
-- SECTION 4 — puc_subject_offerings
--
-- Purpose: Represents one teaching group — a specific subject taught by a
--          specific teacher to a group of students in a given year.
--
--          This is the scheduling anchor for PUC.  Unlike K–10 timetable
--          (class → subjects), PUC schedules offerings directly.
--          Lab batches, language groups, and optional groups are all offerings.
--
-- Key design decisions:
--   • offering_type distinguishes theory / practical / lab_batch
--   • room_number is informational for conflict detection only
--   • max_students helps admin detect over-enrollment
--   • NO FK into any timetable_* table (isolation guarantee)
--
-- FIX 2 APPLIED:
--   • Added group_name VARCHAR(100) — human-readable group label
--     e.g. "Physics Batch 1", "Sanskrit A", "Hindi Language Group"
--   • Added group_code VARCHAR(50) — short code for display/filter
--     e.g. "PHY-B1", "SAN-A", "HIN-GRP"
--   Both columns are nullable to preserve backward compatibility for
--   offerings that do not require group differentiation.
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.puc_subject_offerings (
    id               SERIAL                  PRIMARY KEY,
    school_id        INTEGER                 NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    academic_year_id INTEGER                 NOT NULL
                     REFERENCES public.academic_years(id) ON DELETE CASCADE,
    subject_id       INTEGER                 NOT NULL
                     REFERENCES public.subjects(subject_id) ON DELETE RESTRICT,
    teacher_id       INTEGER                 NOT NULL
                     REFERENCES public.teachers(teacher_id) ON DELETE RESTRICT,
    offering_type    public.puc_offering_type NOT NULL DEFAULT 'theory',
    -- FIX 2: group identifiers for named batches / language groups / lab batches
    group_name       VARCHAR(100),
    -- e.g. "Physics Batch 1", "Sanskrit A", "Hindi Language Group"
    group_code       VARCHAR(50),
    -- e.g. "PHY-B1", "SAN-A", "HIN-GRP" — used for display and filtering
    room_number      VARCHAR(50),
    max_students     INTEGER,
    is_active        BOOLEAN                 NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMPTZ             NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ             NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE public.puc_subject_offerings IS
'A teaching group: one subject, one teacher, one academic year, one delivery mode.
Examples:
  - Physics theory for PCMB batch (offering_type=theory, group_name="Physics Theory")
  - Chemistry lab batch A (offering_type=lab_batch, group_name="Chem Lab A", group_code="CHE-LA")
  - Hindi language group spanning sections A+B (offering_type=theory, group_name="Hindi Group")
  - Sanskrit A vs Sanskrit B differentiated via group_name/group_code.
This is the scheduling anchor — puc_schedule and puc_instructional_sessions
reference this, NOT classes or class_subjects.
The K–10 timetable solver is completely unaware of this table.
group_name and group_code are nullable; set them when an offering is one of
multiple parallel groups for the same subject (e.g., lab batches, language splits).';

CREATE INDEX IF NOT EXISTS idx_puc_off_school_year
    ON public.puc_subject_offerings (school_id, academic_year_id);

CREATE INDEX IF NOT EXISTS idx_puc_off_teacher
    ON public.puc_subject_offerings (teacher_id, academic_year_id);

CREATE INDEX IF NOT EXISTS idx_puc_off_subject_year
    ON public.puc_subject_offerings (subject_id, academic_year_id);

-- ============================================================================
-- SECTION 5 — puc_offering_students
--
-- Purpose: Roster for each offering. Answers "which students attend this
--          teaching group?"  This is what gets iterated when marking attendance.
--
-- Key design decisions:
--   • UNIQUE (offering_id, student_id) prevents double-enrollment in same offering
--   • is_active enables roster changes mid-year without hard deletes
--
-- FIX 3 APPLIED (Option A):
--   • Added subject_id INTEGER NOT NULL — denormalized from the offering for
--     efficient uniqueness enforcement without a FK join.
--   • Added academic_year_id INTEGER NOT NULL — denormalized from the offering
--     to scope the uniqueness check within one academic year.
--   • Added UNIQUE (student_id, subject_id, academic_year_id) — this is the
--     critical cross-offering uniqueness guard. It ensures a student cannot
--     appear in two different offerings of the same subject in the same year
--     (e.g., cannot be in both Physics Batch 1 AND Physics Batch 2 simultaneously).
--   • Service layer MUST populate subject_id and academic_year_id from the
--     resolved offering when inserting into this table.
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.puc_offering_students (
    id               BIGSERIAL   PRIMARY KEY,
    offering_id      INTEGER     NOT NULL
                     REFERENCES public.puc_subject_offerings(id) ON DELETE CASCADE,
    student_id       INTEGER     NOT NULL
                     REFERENCES public.students(student_id) ON DELETE CASCADE,
    school_id        INTEGER     NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    -- FIX 3: denormalized from offering for cross-offering uniqueness enforcement
    subject_id       INTEGER     NOT NULL
                     REFERENCES public.subjects(subject_id) ON DELETE RESTRICT,
    academic_year_id INTEGER     NOT NULL
                     REFERENCES public.academic_years(id) ON DELETE CASCADE,
    is_active        BOOLEAN     NOT NULL DEFAULT TRUE,
    enrolled_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- Prevents double-enrollment within a single offering
    CONSTRAINT uq_puc_offering_student
        UNIQUE (offering_id, student_id)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_puc_student_active_offering
ON public.puc_offering_students (student_id, subject_id, academic_year_id)
WHERE is_active = TRUE;

COMMENT ON TABLE public.puc_offering_students IS
'Roster membership: which students are in each subject offering.
When a teacher opens attendance for a session, the system resolves the
enrolled students from this table via the session→offering relationship.
Supports language groups (students from multiple sections in one offering)
and lab batches (subset of a combination split for practical sessions).

CROSS-OFFERING UNIQUENESS:
  UNIQUE(student_id, subject_id, academic_year_id) ensures a student belongs
  to exactly ONE offering per subject per year. This prevents accidental
  double-assignment across batches (e.g., Physics Batch 1 + Physics Batch 2).
  The service layer must denormalize subject_id and academic_year_id from
  the offering row when inserting here.

NOTE: To move a student from one batch to another:
  1. Set is_active=FALSE on the old row (do NOT delete — audit trail).
  2. Insert a new row for the target offering.
  The UNIQUE constraint covers all rows including inactive ones.
  If re-assignment is needed, DELETE the old row first or use a tombstone
  pattern with a separate active-only partial unique index if business
  rules allow re-assignment.';

CREATE INDEX IF NOT EXISTS idx_puc_os_student
    ON public.puc_offering_students (student_id);

CREATE INDEX IF NOT EXISTS idx_puc_os_school
    ON public.puc_offering_students (school_id);

CREATE INDEX IF NOT EXISTS idx_puc_os_offering_active
    ON public.puc_offering_students (offering_id, is_active)
    WHERE is_active = TRUE;

CREATE INDEX IF NOT EXISTS idx_puc_os_student_subject_year
    ON public.puc_offering_students (student_id, subject_id, academic_year_id);

-- ============================================================================
-- SECTION 6 — puc_schedule
--
-- Purpose: Manually-entered weekly timetable for PUC offerings.
--          This is COMPLETELY SEPARATE from the K–10 CP-SAT solver.
--          Admin enters the schedule; the system generates sessions from it.
--
-- Key design decisions:
--   • day_of_week 1–7 (ISO: 1=Monday)
--   • UNIQUE on (school_id, academic_year_id, offering_id, day_of_week,
--     period_number) prevents duplicate slots per offering
--   • Conflict detection (teacher double-booking, room clash) is done at
--     service layer, NOT via DB constraints, for richer error messages
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.puc_schedule (
    id               SERIAL      PRIMARY KEY,
    school_id        INTEGER     NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    academic_year_id INTEGER     NOT NULL
                     REFERENCES public.academic_years(id) ON DELETE CASCADE,
    offering_id      INTEGER     NOT NULL
                     REFERENCES public.puc_subject_offerings(id) ON DELETE CASCADE,
    day_of_week      SMALLINT    NOT NULL,
    period_number    SMALLINT    NOT NULL,
    start_time       TIME,
    end_time         TIME,
    room_number      VARCHAR(50),
    is_active        BOOLEAN     NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_puc_sched_day
        CHECK (day_of_week BETWEEN 1 AND 7),
    CONSTRAINT chk_puc_sched_period
        CHECK (period_number >= 1),
    CONSTRAINT chk_puc_sched_times
        CHECK (start_time IS NULL OR end_time IS NULL OR end_time > start_time),
    CONSTRAINT uq_puc_schedule_slot
        UNIQUE (school_id, academic_year_id, offering_id, day_of_week, period_number)
);

COMMENT ON TABLE public.puc_schedule IS
'Manually-entered weekly recurring schedule for PUC subject offerings.
Completely isolated from the K–10 timetable solver — the solver never
reads or writes this table.
A daily cron job (or on-demand API call) uses this table to generate
puc_instructional_sessions for each working day.
Conflict detection (teacher double-booked, room clash) is enforced at
service layer using queries against this table + puc_subject_offerings.';

CREATE INDEX IF NOT EXISTS idx_puc_sched_school_day
    ON public.puc_schedule (school_id, day_of_week, period_number);

CREATE INDEX IF NOT EXISTS idx_puc_sched_offering
    ON public.puc_schedule (offering_id);

-- ============================================================================
-- SECTION 7 — puc_instructional_sessions
--
-- Purpose: Concrete per-date session records generated from puc_schedule.
--          Attendance is recorded against sessions, not against the schedule.
--          This gives an immutable log of "what was conducted on which date."
--
-- Key design decisions:
--   • Generated daily from puc_schedule (cron or on-demand)
--   • is_cancelled supports ad-hoc cancellations without deleting the record
--   • conducted_by allows a substitute teacher to override the offering teacher
--   • UNIQUE (offering_id, session_date, period_number) prevents duplicate sessions
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.puc_instructional_sessions (
    id            BIGSERIAL               PRIMARY KEY,
    school_id     INTEGER                 NOT NULL
                  REFERENCES public.schools(school_id) ON DELETE CASCADE,
    offering_id   INTEGER                 NOT NULL
                  REFERENCES public.puc_subject_offerings(id) ON DELETE CASCADE,
    session_date  DATE                    NOT NULL,
    period_number SMALLINT,
    session_type  public.puc_session_type NOT NULL DEFAULT 'theory',
    start_time    TIME,
    end_time      TIME,
    topic         VARCHAR(255),
    -- optional: what was taught
    conducted_by  UUID
                  REFERENCES public.profiles(user_id) ON DELETE SET NULL,
    -- NULL = use offering.teacher_id
    is_cancelled  BOOLEAN                 NOT NULL DEFAULT FALSE,
    created_at    TIMESTAMPTZ             NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_puc_session
        UNIQUE (offering_id, session_date, period_number),
    CONSTRAINT chk_puc_sess_date
        CHECK (session_date >= '2020-01-01')
);

COMMENT ON TABLE public.puc_instructional_sessions IS
'Concrete per-date sessions generated from puc_schedule.
Attendance rows in puc_subject_attendance reference session_id from this table.
This table is the immutable audit trail of instructional delivery.
Sessions can be cancelled (is_cancelled=true) without deletion — cancelled
sessions still count as "conducted" for schedule purposes but do NOT count
toward student attendance denominators (filtered at service layer).
The K–10 timetable solver is completely unaware of this table.';

CREATE INDEX IF NOT EXISTS idx_puc_sess_date
    ON public.puc_instructional_sessions (school_id, session_date);

CREATE INDEX IF NOT EXISTS idx_puc_sess_offering_date
    ON public.puc_instructional_sessions (offering_id, session_date);

CREATE INDEX IF NOT EXISTS idx_puc_sess_conducted_by
    ON public.puc_instructional_sessions (conducted_by)
    WHERE conducted_by IS NOT NULL;

-- ============================================================================
-- SECTION 8 — puc_subject_attendance (PARTITIONED)
--
-- Purpose: Per-session attendance record for each student.
--          This is the compliance-critical table — 75% per subject rule
--          is computed from this data.
--
-- Key design decisions:
--   • RANGE PARTITIONED by attendance_date (monthly) — mirrors the
--     existing student_attendance partitioning strategy
--   • Composite index (student_id, subject_id, attendance_date) optimises
--     eligibility queries
--   • ON CONFLICT DO UPDATE (upsert) for idempotent re-marking
--   • school_id denormalized for RLS and multi-tenant isolation
--   • subject_id denormalized from offering → session chain for fast querying
--
-- FIX 4 APPLIED:
--   • Added cascade_source VARCHAR(50) — populated when is_cascade = TRUE
--     to trace the origin of auto-filled rows.
--     Examples: 'daily_attendance_bulk', 'api_cascade_endpoint', 'import_job'
--     NULL when is_cascade = FALSE (teacher manually marked).
--
-- UNIQUENESS ON PARTITIONED TABLE:
--   PostgreSQL requires UNIQUE constraints on partitioned tables to include
--   the partition key (attendance_date). A global UNIQUE(session_id, student_id)
--   WITHOUT the partition key is NOT supported on a RANGE-partitioned table
--   in PostgreSQL < 17.
--
--   CHOSEN APPROACH: Per-partition UNIQUE(session_id, student_id, attendance_date)
--   is added to each monthly partition via the DO block below.
--   The attendance_date is always the session date, so this is semantically
--   equivalent to UNIQUE(session_id, student_id) within any given month.
--   Cross-partition duplicates for the same (session_id, student_id) are
--   impossible in practice because a session_id has exactly one session_date.
--
--   SERVICE LAYER NOTE: Use INSERT ... ON CONFLICT (session_id, student_id,
--   attendance_date) DO UPDATE SET ... for idempotent upserts on each partition.
--
-- WARNING: You MUST create monthly child partitions before data can be inserted.
--          Example partitions are created below for 2026 and 2027.
--          Add to partition_maintenance.py to auto-create future months.
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance (
    id               BIGSERIAL                       NOT NULL,
    school_id        INTEGER                         NOT NULL,
    student_id       INTEGER                         NOT NULL,
    session_id       BIGINT                          NOT NULL,
    subject_id       INTEGER                         NOT NULL,
    -- denormalized from offering for query performance
    offering_id      INTEGER                         NOT NULL,
    -- denormalized from session for query performance
    attendance_date  DATE                            NOT NULL,
    status           public.puc_attendance_status    NOT NULL,
    session_type     public.puc_session_type         NOT NULL DEFAULT 'theory',
    is_cascade       BOOLEAN                         NOT NULL DEFAULT FALSE,
    -- true = auto-filled from daily attendance, overridable by teacher
    -- FIX 4: cascade_source traces origin of auto-filled rows
    cascade_source   VARCHAR(50),
    -- populated when is_cascade = TRUE
    -- examples: 'daily_attendance_bulk', 'api_cascade_endpoint', 'import_job'
    -- NULL when is_cascade = FALSE (teacher manually marked the session)
    recorded_by      UUID
                     REFERENCES public.profiles(user_id) ON DELETE SET NULL,
    created_at       TIMESTAMPTZ                     NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ                     NOT NULL DEFAULT NOW(),

    -- Composite PK must include partition key
    PRIMARY KEY (id, attendance_date),

    -- Foreign keys (FK to partitioned parent supported in PG 12+)
    CONSTRAINT fk_puc_sa_school
        FOREIGN KEY (school_id) REFERENCES public.schools(school_id) ON DELETE CASCADE,
    CONSTRAINT fk_puc_sa_student
        FOREIGN KEY (student_id) REFERENCES public.students(student_id) ON DELETE CASCADE,
    CONSTRAINT fk_puc_sa_session
        FOREIGN KEY (session_id) REFERENCES public.puc_instructional_sessions(id) ON DELETE CASCADE,
    CONSTRAINT fk_puc_sa_subject
        FOREIGN KEY (subject_id) REFERENCES public.subjects(subject_id) ON DELETE RESTRICT,
    CONSTRAINT fk_puc_sa_offering
        FOREIGN KEY (offering_id) REFERENCES public.puc_subject_offerings(id) ON DELETE CASCADE,

    CONSTRAINT chk_puc_sa_date
        CHECK (attendance_date >= '2020-01-01'),

    -- cascade_source must be set iff is_cascade is TRUE
    CONSTRAINT chk_puc_sa_cascade_source
        CHECK (
            (is_cascade = FALSE AND cascade_source IS NULL)
            OR (is_cascade = TRUE AND cascade_source IS NOT NULL)
        )

) PARTITION BY RANGE (attendance_date);

COMMENT ON TABLE public.puc_subject_attendance IS
'Per-session subject attendance for PUC students. RANGE partitioned by attendance_date
(monthly), mirroring the existing student_attendance partition strategy.

This table is the source-of-truth for the 75% eligibility rule (per subject,
theory and practical tracked via session_type).

is_cascade=TRUE marks rows auto-created from daily attendance bulk-marking
(hybrid school mode). cascade_source identifies the system/process that created
the cascade row (e.g., ''daily_attendance_bulk'', ''import_job'').
Teachers can override per session by calling the attendance marking API —
this sets is_cascade=FALSE and updates recorded_by.

UNIQUENESS CONSTRAINT DESIGN (per-partition):
  A global UNIQUE(session_id, student_id) without the partition key is not
  supported in PostgreSQL on RANGE-partitioned tables (PG < 17).
  Instead, each monthly partition has:
    UNIQUE(session_id, student_id, attendance_date)
  This is semantically identical because a session always maps to exactly
  one date. Cross-partition duplicates for the same session+student pair
  are structurally impossible (one session = one date = one partition).
  For upserts, use: INSERT ... ON CONFLICT (session_id, student_id, attendance_date)
  DO UPDATE SET status = EXCLUDED.status, ...

NEVER use this table for K–10 students — use student_attendance instead.
Add monthly partitions via partition_maintenance.py scheduler.';

-- ── Indexes on the parent table (inherited by each partition) ──────────────

CREATE INDEX IF NOT EXISTS idx_puc_sa_student_subject_date
    ON public.puc_subject_attendance (student_id, subject_id, attendance_date);

CREATE INDEX IF NOT EXISTS idx_puc_sa_school_date
    ON public.puc_subject_attendance (school_id, attendance_date);

CREATE INDEX IF NOT EXISTS idx_puc_sa_session
    ON public.puc_subject_attendance (session_id);

CREATE INDEX IF NOT EXISTS idx_puc_sa_offering_date
    ON public.puc_subject_attendance (offering_id, attendance_date);

CREATE INDEX IF NOT EXISTS idx_puc_sa_cascade
    ON public.puc_subject_attendance (is_cascade, cascade_source)
    WHERE is_cascade = TRUE;

-- ── Monthly child partitions for academic year 2026 ───────────────────────
-- Pattern mirrors student_attendance_2026_* in the existing schema.
-- Add equivalent blocks in partition_maintenance.py for auto-creation.

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2026_01
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2026-01-01') TO ('2026-02-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2026_02
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2026-02-01') TO ('2026-03-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2026_03
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2026-03-01') TO ('2026-04-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2026_04
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2026-04-01') TO ('2026-05-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2026_05
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2026-05-01') TO ('2026-06-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2026_06
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2026-06-01') TO ('2026-07-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2026_07
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2026-07-01') TO ('2026-08-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2026_08
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2026-08-01') TO ('2026-09-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2026_09
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2026-09-01') TO ('2026-10-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2026_10
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2026-10-01') TO ('2026-11-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2026_11
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2026-11-01') TO ('2026-12-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2026_12
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2026-12-01') TO ('2027-01-01');

-- ── 2027 partitions (next academic year) ──────────────────────────────────

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2027_01
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2027-01-01') TO ('2027-02-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2027_02
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2027-02-01') TO ('2027-03-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2027_03
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2027-03-01') TO ('2027-04-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2027_04
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2027-04-01') TO ('2027-05-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2027_05
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2027-05-01') TO ('2027-06-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2027_06
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2027-06-01') TO ('2027-07-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2027_07
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2027-07-01') TO ('2027-08-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2027_08
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2027-08-01') TO ('2027-09-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2027_09
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2027-09-01') TO ('2027-10-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2027_10
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2027-10-01') TO ('2027-11-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2027_11
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2027-11-01') TO ('2027-12-01');

CREATE TABLE IF NOT EXISTS public.puc_subject_attendance_2027_12
    PARTITION OF public.puc_subject_attendance
    FOR VALUES FROM ('2027-12-01') TO ('2028-01-01');

-- ── Unique constraint per partition (prevents double-marking) ─────────────
-- Adds UNIQUE(session_id, student_id, attendance_date) to each monthly
-- partition. attendance_date is included because it is the partition key
-- and PostgreSQL requires partition key columns in unique constraints on
-- partitioned tables (PG < 17 limitation).
--
-- This is semantically equivalent to UNIQUE(session_id, student_id) because
-- a given session always has exactly one date — cross-partition duplicates
-- for the same (session_id, student_id) pair are structurally impossible.
--
-- For upserts use:
--   INSERT INTO puc_subject_attendance (...) VALUES (...)
--   ON CONFLICT (session_id, student_id, attendance_date)
--   DO UPDATE SET status = EXCLUDED.status, updated_at = NOW(), ...

DO $$
DECLARE
    r RECORD;
    sql TEXT;
BEGIN
    FOR r IN
        SELECT tablename FROM pg_tables
        WHERE schemaname = 'public'
          AND tablename LIKE 'puc_subject_attendance_20%'
    LOOP
        sql := format(
            'ALTER TABLE public.%I ADD CONSTRAINT uq_%s_session_student
             UNIQUE (session_id, student_id, attendance_date)',
            r.tablename, r.tablename
        );
        BEGIN
            EXECUTE sql;
        EXCEPTION WHEN duplicate_object THEN
            NULL; -- constraint already exists, safe to skip
        WHEN OTHERS THEN
            RAISE NOTICE 'Skipping unique constraint on %: %', r.tablename, SQLERRM;
        END;
    END LOOP;
END;
$$;

-- ============================================================================
-- SECTION 9 — puc_internal_assessments
--
-- Purpose: IA ledger — one row per student per subject per IA component.
--          The aggregate (scaled to 20 marks) is computed at service layer.
--
-- FIX 1 + FIX 5 APPLIED:
--   REMOVED:
--     • component_type puc_ia_component — replaced by component_key VARCHAR(50)
--     • is_frozen BOOLEAN — hard freeze removed entirely
--
--   ADDED:
--     • component_key VARCHAR(50) NOT NULL
--         Free-form key matching puc_ia_config.component_key.
--         Examples: 'unit_test_1', 'assignment', 'viva', 'record_book'.
--         No FK constraint — intentional: puc_ia_config is the validation
--         boundary (enforced at service layer) to allow flexibility when
--         config changes without cascading FK violations.
--
--     • is_locked BOOLEAN NOT NULL DEFAULT FALSE
--         Soft advisory lock. When TRUE, the service layer raises a warning
--         or requires elevated role to proceed — but the DB does NOT block
--         writes. This supports the real-world PUC workflow where records
--         must remain auditable and correctable even after board submission.
--         The service layer checks this flag and logs overrides.
--
--     • last_modified_by UUID REFERENCES profiles(user_id)
--         Tracks who last edited this row. Combined with updated_at and
--         change_log, this provides a complete 3-part audit trail.
--
--     • change_log JSONB
--         Append-only audit log of edits. Each entry records:
--         {"at": "<timestamp>", "by": "<user_id>", "field": "marks_obtained",
--          "old": 14, "new": 16, "note": "correction after recheck"}
--         The service layer appends to this array on each UPDATE.
--         DB never auto-writes to this — it is fully service-managed.
--
--   UNIQUE CONSTRAINT updated:
--     • Now uses component_key instead of component_type
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.puc_internal_assessments (
    id               BIGSERIAL       PRIMARY KEY,
    school_id        INTEGER         NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    student_id       INTEGER         NOT NULL
                     REFERENCES public.students(student_id) ON DELETE CASCADE,
    academic_year_id INTEGER         NOT NULL
                     REFERENCES public.academic_years(id) ON DELETE CASCADE,
    subject_id       INTEGER         NOT NULL
                     REFERENCES public.subjects(subject_id) ON DELETE RESTRICT,

    -- FIX 1 + FIX 5: dynamic component key — no ENUM dependency
    -- Must match a component_key value in puc_ia_config for this school/year/subject
    -- Service layer validates this relationship before insert/update
    component_key    VARCHAR(50)     NOT NULL,
    -- e.g. 'unit_test_1', 'unit_test_2', 'assignment', 'viva', 'record_book'

    max_marks        NUMERIC(5,2)    NOT NULL,
    marks_obtained   NUMERIC(5,2),
    assessment_date  DATE,
    assessed_by      UUID
                     REFERENCES public.profiles(user_id) ON DELETE SET NULL,
    remarks          TEXT,

    -- FIX 1: Soft advisory lock — replaces is_frozen hard lock
    -- When TRUE: service layer requires elevated role or explicit override flag
    -- DB does NOT enforce a write block — records remain correctable with audit trail
    is_locked        BOOLEAN         NOT NULL DEFAULT FALSE,

    -- FIX 1: Last modifier for audit trail
    last_modified_by UUID
                     REFERENCES public.profiles(user_id) ON DELETE SET NULL,

    -- FIX 1: Append-only audit log managed by service layer
    -- Format: [{"at": "2026-05-01T10:00:00Z", "by": "<uuid>",
    --            "field": "marks_obtained", "old": 14, "new": 16,
    --            "note": "correction after recheck", "override_locked": false}]
    change_log       JSONB,

    created_at       TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    -- FIX 5: Updated UNIQUE to use component_key (was component_type ENUM)
    CONSTRAINT uq_puc_ia_component
        UNIQUE (school_id, student_id, academic_year_id, subject_id, component_key),

    CONSTRAINT chk_puc_ia_max_marks
        CHECK (max_marks > 0),
    CONSTRAINT chk_puc_ia_marks_obtained
        CHECK (marks_obtained IS NULL OR (marks_obtained >= 0 AND marks_obtained <= max_marks)),

    CONSTRAINT chk_puc_internal_assessments_component_key
        CHECK (component_key ~ '^[a-z0-9_]+$')
);

COMMENT ON TABLE public.puc_internal_assessments IS
'IA ledger: one row per student per subject per IA component.
The 20-mark IA total is computed at service layer by summing component marks,
scaling each by the weightage defined in puc_ia_config, and capping at ia_max.

COMPONENT KEYS:
  component_key is a free-form VARCHAR(50) that must match a component_key
  value in puc_ia_config for the same school/year/subject combination.
  The service layer enforces this relationship — no DB FK is used intentionally
  to allow component config changes without cascading FK violations on existing data.

SOFT LOCK (is_locked):
  is_locked=TRUE signals the service layer to warn or require elevated role before
  allowing further edits. The DB itself does NOT block writes — this is by design.
  Real-world PUC colleges must be able to correct records even after board submission.
  All edits are captured in change_log and reflected in last_modified_by + updated_at.

AUDIT TRAIL:
  Three-part audit trail:
    1. updated_at — timestamp of last change (trigger-managed)
    2. last_modified_by — UUID of user who made the last change (service-managed)
    3. change_log — JSONB array of all edits with field, old/new values, note (service-managed)
  Service layer appends to change_log on every UPDATE. Never truncate change_log.

Board exam attempts store the IA total as a snapshot (ia_marks in
puc_board_exam_attempts) at the point of eligibility snapshot creation.
Post-snapshot amendments to puc_internal_assessments do NOT auto-update
the snapshot — a new snapshot must be created if IA changes materially.';

CREATE INDEX IF NOT EXISTS idx_puc_ia_student_subject_year
    ON public.puc_internal_assessments (student_id, subject_id, academic_year_id);

CREATE INDEX IF NOT EXISTS idx_puc_ia_school_year
    ON public.puc_internal_assessments (school_id, academic_year_id);

CREATE INDEX IF NOT EXISTS idx_puc_ia_locked
    ON public.puc_internal_assessments (school_id, is_locked)
    WHERE is_locked = TRUE;

-- ============================================================================
-- SECTION 10 — puc_practical_records
--
-- Purpose: Tracks lab experiment completion per student per subject.
--          Board compliance requires a minimum number of experiments to be
--          completed and record books submitted.
--
-- Key design decisions:
--   • experiment_number + experiment_name identify the specific experiment
--   • record_submitted tracks book-submission compliance
--   • examiner_type distinguishes internal vs external practical exams
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.puc_practical_records (
    id                  BIGSERIAL                   PRIMARY KEY,
    school_id           INTEGER                     NOT NULL
                        REFERENCES public.schools(school_id) ON DELETE CASCADE,
    student_id          INTEGER                     NOT NULL
                        REFERENCES public.students(student_id) ON DELETE CASCADE,
    academic_year_id    INTEGER                     NOT NULL
                        REFERENCES public.academic_years(id) ON DELETE CASCADE,
    subject_id          INTEGER                     NOT NULL
                        REFERENCES public.subjects(subject_id) ON DELETE RESTRICT,
    experiment_number   SMALLINT,
    experiment_name     VARCHAR(255),
    date_conducted      DATE,
    marks_obtained      NUMERIC(5,2),
    max_marks           NUMERIC(5,2),
    record_submitted    BOOLEAN                     NOT NULL DEFAULT FALSE,
    viva_marks          NUMERIC(5,2),
    examiner_type       public.puc_examiner_type,
    remarks             TEXT,
    created_at          TIMESTAMPTZ                 NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ                 NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_puc_pr_marks
        CHECK (marks_obtained IS NULL OR max_marks IS NULL
               OR (marks_obtained >= 0 AND marks_obtained <= max_marks)),
    CONSTRAINT chk_puc_pr_viva
        CHECK (viva_marks IS NULL OR viva_marks >= 0)
);

COMMENT ON TABLE public.puc_practical_records IS
'Lab experiment compliance records per student per subject.
Service layer computes: completed_count vs required_count (from subject config).
Board compliance check: record_submitted=TRUE for all required experiments.
Both internal (teacher) and external (board examiner) practical marks recorded here.
Used in eligibility_check before board exam attempt registration.';

CREATE INDEX IF NOT EXISTS idx_puc_pr_student_subject_year
    ON public.puc_practical_records (student_id, subject_id, academic_year_id);

CREATE INDEX IF NOT EXISTS idx_puc_pr_school_year
    ON public.puc_practical_records (school_id, academic_year_id);

-- ============================================================================
-- SECTION 11 — puc_board_exam_attempts
--
-- Purpose: Stores board exam marks for up to 3 attempts per student per
--          subject per year.  Best-of logic is computed at service layer.
--
-- Key design decisions:
--   • attempt_number CHECK (1–3) enforces Karnataka PUC board rules
--   • total_marks is a GENERATED ALWAYS column (theory + practical + ia)
--   • is_best_attempt is maintained by the mark_best_attempt service method
--   • ia_marks stores the frozen snapshot from puc_internal_assessments
--   • hall_ticket_no is the board-issued identifier for the attempt
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.puc_board_exam_attempts (
    id               BIGSERIAL       PRIMARY KEY,
    school_id        INTEGER         NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    student_id       INTEGER         NOT NULL
                     REFERENCES public.students(student_id) ON DELETE CASCADE,
    academic_year_id INTEGER         NOT NULL
                     REFERENCES public.academic_years(id) ON DELETE CASCADE,
    subject_id       INTEGER         NOT NULL
                     REFERENCES public.subjects(subject_id) ON DELETE RESTRICT,
    puc_year         SMALLINT        NOT NULL,
    -- 1 = 1st PUC (11th), 2 = 2nd PUC (12th)
    attempt_number   SMALLINT        NOT NULL,
    theory_marks     NUMERIC(5,2),
    theory_max       NUMERIC(5,2)    NOT NULL DEFAULT 70,
    practical_marks  NUMERIC(5,2),
    practical_max    NUMERIC(5,2),
    ia_marks         NUMERIC(5,2),
    -- snapshot of IA total at eligibility snapshot creation time
    ia_max           NUMERIC(5,2)    NOT NULL DEFAULT 20,
    total_marks      NUMERIC(7,2)    GENERATED ALWAYS AS (
                         COALESCE(theory_marks, 0)
                         + COALESCE(practical_marks, 0)
                         + COALESCE(ia_marks, 0)
                     ) STORED,
    total_max        NUMERIC(7,2)    GENERATED ALWAYS AS (
                         theory_max
                         + COALESCE(practical_max, 0)
                         + ia_max
                     ) STORED,
    is_pass          BOOLEAN,
    result_date      DATE,
    hall_ticket_no   VARCHAR(50),
    is_best_attempt  BOOLEAN         NOT NULL DEFAULT FALSE,
    created_at       TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_puc_bea_attempt
        UNIQUE (school_id, student_id, academic_year_id, subject_id, attempt_number),
    CONSTRAINT chk_puc_bea_puc_year
        CHECK (puc_year IN (1, 2)),
    CONSTRAINT chk_puc_bea_attempt_number
        CHECK (attempt_number BETWEEN 1 AND 3),
    CONSTRAINT chk_puc_bea_theory_marks
        CHECK (theory_marks IS NULL OR (theory_marks >= 0 AND theory_marks <= theory_max)),
    CONSTRAINT chk_puc_bea_practical_marks
        CHECK (practical_marks IS NULL OR practical_max IS NULL
               OR (practical_marks >= 0 AND practical_marks <= practical_max)),
    CONSTRAINT chk_puc_bea_ia_marks
        CHECK (ia_marks IS NULL OR (ia_marks >= 0 AND ia_marks <= ia_max))
);

COMMENT ON TABLE public.puc_board_exam_attempts IS
'Board exam marks per student per subject, supporting up to 3 attempts
(Exam 1, Exam 2, Exam 3) per Karnataka PUC rules.
total_marks and total_max are GENERATED columns — never set them directly.
is_best_attempt=TRUE is maintained by the mark_best_attempt() service method
which clears all other attempts and sets the highest-scoring one.
ia_marks stores the IA snapshot locked at board registration time (from
puc_eligibility_snapshots.ia_marks_frozen) — it does NOT update if IA is
later amended in puc_internal_assessments.
Report card aggregation uses only rows where is_best_attempt=TRUE.';

CREATE INDEX IF NOT EXISTS idx_puc_bea_student_year
    ON public.puc_board_exam_attempts (student_id, academic_year_id);

CREATE INDEX IF NOT EXISTS idx_puc_bea_school_year
    ON public.puc_board_exam_attempts (school_id, academic_year_id);

CREATE INDEX IF NOT EXISTS idx_puc_bea_best
    ON public.puc_board_exam_attempts (student_id, academic_year_id, is_best_attempt)
    WHERE is_best_attempt = TRUE;

-- ============================================================================
-- SECTION 12 — puc_eligibility_snapshots
--
-- Purpose: Frozen snapshot of attendance eligibility computed at the moment
--          of board exam registration.  Provides an audit-proof record of
--          why a student was or was not allowed to appear.
--
-- Key design decisions:
--   • Created once per registration event; never updated
--   • Stores both theory and practical percentages separately
--   • ineligibility_reason is a human-readable string for admin reference
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.puc_eligibility_snapshots (
    id                          BIGSERIAL       PRIMARY KEY,
    school_id                   INTEGER         NOT NULL
                                REFERENCES public.schools(school_id) ON DELETE CASCADE,
    student_id                  INTEGER         NOT NULL
                                REFERENCES public.students(student_id) ON DELETE CASCADE,
    academic_year_id            INTEGER         NOT NULL
                                REFERENCES public.academic_years(id) ON DELETE CASCADE,
    subject_id                  INTEGER         NOT NULL
                                REFERENCES public.subjects(subject_id) ON DELETE RESTRICT,
    snapshot_date               DATE            NOT NULL DEFAULT CURRENT_DATE,
    total_theory_sessions       INTEGER         NOT NULL DEFAULT 0,
    attended_theory_sessions    INTEGER         NOT NULL DEFAULT 0,
    theory_attendance_pct       NUMERIC(5,2)    NOT NULL DEFAULT 0,
    total_practical_sessions    INTEGER,
    attended_practical_sessions INTEGER,
    practical_attendance_pct    NUMERIC(5,2),
    ia_marks_frozen             NUMERIC(5,2),
    -- IA total computed from puc_internal_assessments at snapshot time
    is_eligible                 BOOLEAN         NOT NULL,
    ineligibility_reason        TEXT,
    -- populated when is_eligible = FALSE
    created_at                  TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_puc_es_theory_pct
        CHECK (theory_attendance_pct BETWEEN 0 AND 100),
    CONSTRAINT chk_puc_es_practical_pct
        CHECK (practical_attendance_pct IS NULL
               OR practical_attendance_pct BETWEEN 0 AND 100),
    CONSTRAINT chk_puc_es_attended_theory
        CHECK (attended_theory_sessions <= total_theory_sessions),
    CONSTRAINT chk_puc_es_attended_practical
        CHECK (attended_practical_sessions IS NULL
               OR total_practical_sessions IS NULL
               OR attended_practical_sessions <= total_practical_sessions)
);

COMMENT ON TABLE public.puc_eligibility_snapshots IS
'Immutable snapshot of board exam eligibility at registration time.
Created by the eligibility_service.create_snapshot() method.
Never updated after creation — any re-computation creates a new snapshot.
Provides a complete audit trail: "On <date>, student <X> had <Y>% theory
attendance in <subject>, IA marks of <Z>, and was [eligible/ineligible] because…"
ia_marks_frozen is computed from puc_internal_assessments at snapshot time;
if IA is later amended, a new snapshot must be created before finalizing board entries.
Used by admins and auditors; never used in eligibility computation (use
live puc_subject_attendance for that).';

CREATE INDEX IF NOT EXISTS idx_puc_es_student_year
    ON public.puc_eligibility_snapshots (student_id, academic_year_id);

CREATE INDEX IF NOT EXISTS idx_puc_es_school_year
    ON public.puc_eligibility_snapshots (school_id, academic_year_id);

-- ============================================================================
-- SECTION 13 — puc_ia_config
--
-- Purpose: School-level configuration of IA component definitions.
--          This is the SOURCE OF TRUTH for which IA components exist,
--          what they are called, their max marks, and their weightage
--          toward the 20-mark IA total.
--
--          puc_internal_assessments.component_key must match a component_key
--          value from this table (validated at service layer, not DB FK).
--
-- FIX 6 APPLIED:
--   REMOVED:
--     • component_type puc_ia_component — ENUM dependency eliminated
--
--   ADDED:
--     • component_key VARCHAR(50) NOT NULL
--         The canonical key used throughout the system. Must be unique per
--         school/year/subject combination. Examples: 'unit_test_1', 'viva'.
--         Schools define their own keys — no enum migration needed for new types.
--
--     • weightage NUMERIC(5,2) NOT NULL
--         Each component's contribution toward the 20-mark IA cap.
--         Service layer validates: SUM(weightage) per (school, year, subject)
--         must not exceed ia_max from puc_combination_subjects (typically 20).
--         The IA total formula:
--           ia_total = SUM( (marks_obtained / max_marks) * weightage )
--           capped at ia_max_marks from puc_combination_subjects.
--
--   UNIQUE CONSTRAINT updated:
--     • Now uses component_key instead of component_type
-- ============================================================================

CREATE TABLE IF NOT EXISTS public.puc_ia_config (
    id               SERIAL          PRIMARY KEY,
    school_id        INTEGER         NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    academic_year_id INTEGER         NOT NULL
                     REFERENCES public.academic_years(id) ON DELETE CASCADE,
    subject_id       INTEGER
                     REFERENCES public.subjects(subject_id) ON DELETE CASCADE,
    -- NULL = applies as default to all subjects in this school/year;
    -- subject-specific rows override the default

    -- FIX 6: dynamic component key replacing the puc_ia_component ENUM
    component_key    VARCHAR(50)     NOT NULL,
    -- school-defined key: 'unit_test_1', 'unit_test_2', 'assignment', 'viva', etc.
    -- Must match puc_internal_assessments.component_key for data consistency.
    -- Service layer enforces this relationship.

    display_name     VARCHAR(100)    NOT NULL,
    -- human-readable label: "Unit Test I", "Record Work", "Viva Voce"

    max_marks        NUMERIC(5,2)    NOT NULL,
    -- maximum raw marks for this component (e.g. 20 for a unit test out of 20)

    -- FIX 6: weightage toward the 20-mark IA cap
    -- Example: unit_test (max=20, weightage=5) means the test contributes
    -- up to 5 marks to the final 20-mark IA total (scaled: obtained/20 * 5)
    weightage        NUMERIC(5,2)    NOT NULL,

    display_order    SMALLINT        NOT NULL DEFAULT 0,
    is_active        BOOLEAN         NOT NULL DEFAULT TRUE,
    created_at       TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    -- FIX 6: Updated UNIQUE to use component_key (was component_type ENUM)
    CONSTRAINT uq_puc_ia_config
        UNIQUE (school_id, academic_year_id, subject_id, component_key),

    CONSTRAINT chk_puc_ia_config_max
        CHECK (max_marks > 0),
    CONSTRAINT chk_puc_ia_config_weightage
        CHECK (weightage > 0),

    CONSTRAINT chk_puc_ia_config_component_key
        CHECK (component_key ~ '^[a-z0-9_]+$')
);

COMMENT ON TABLE public.puc_ia_config IS
'SOURCE OF TRUTH for IA component definitions per school/year/subject.
Defines which IA components exist, their display names, raw mark caps, and
their weightage contribution toward the 20-mark board IA total.

component_key is the canonical identifier used by puc_internal_assessments.
Schools define their own component keys without any migration needed.
Common examples: unit_test_1, unit_test_2, unit_test_3, assignment, viva,
record_book, project, practical_journal.

subject_id=NULL rows apply as the school-wide default for all subjects
in that academic year. Subject-specific rows (subject_id IS NOT NULL) override
the default for that particular subject.

WEIGHTAGE VALIDATION (service layer):
  Before inserting or updating, service must verify:
    SUM(weightage) across all active components for (school, year, subject)
    does not exceed ia_max from puc_combination_subjects (typically 20 marks).
  This is not enforced at DB level (SUM across rows cannot be expressed as
  a simple CHECK constraint) — it is enforced at service layer exclusively.

IA TOTAL FORMULA (service layer):
  ia_total = SUM( (ia.marks_obtained / cfg.max_marks) * cfg.weightage )
  Capped at: puc_combination_subjects.ia_max_marks for that subject.

RELATIONSHIP TO puc_internal_assessments:
  puc_internal_assessments.component_key must exist as a component_key in
  this table for the same (school_id, academic_year_id, subject_id).
  This is NOT enforced as a DB FK — service layer validates on insert/update.
  Rationale: allows retiring a component_key from config without cascading
  delete of historical IA records.';

CREATE INDEX IF NOT EXISTS idx_puc_ia_config_school_year
    ON public.puc_ia_config (school_id, academic_year_id);

CREATE INDEX IF NOT EXISTS idx_puc_ia_config_subject
    ON public.puc_ia_config (school_id, academic_year_id, subject_id);

-- ============================================================================
-- SECTION 14 — TRIGGERS (updated_at maintenance)
--
-- Following the same pattern as the existing codebase:
-- Each table gets a lightweight dedicated function matching existing style.
-- update_updated_at_column() is a shared function already defined in the DB.
-- ============================================================================

-- puc_combinations updated_at
CREATE OR REPLACE FUNCTION public.set_updated_at_puc_combinations()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$;
DROP TRIGGER IF EXISTS trg_puc_combinations_updated_at ON public.puc_combinations;
CREATE TRIGGER trg_puc_combinations_updated_at
    BEFORE UPDATE ON public.puc_combinations
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at_puc_combinations();

-- puc_subject_offerings updated_at
CREATE OR REPLACE FUNCTION public.set_updated_at_puc_subject_offerings()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$;
DROP TRIGGER IF EXISTS trg_puc_subject_offerings_updated_at ON public.puc_subject_offerings;
CREATE TRIGGER trg_puc_subject_offerings_updated_at
    BEFORE UPDATE ON public.puc_subject_offerings
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at_puc_subject_offerings();

-- puc_schedule updated_at
CREATE OR REPLACE FUNCTION public.set_updated_at_puc_schedule()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$;
DROP TRIGGER IF EXISTS trg_puc_schedule_updated_at ON public.puc_schedule;
CREATE TRIGGER trg_puc_schedule_updated_at
    BEFORE UPDATE ON public.puc_schedule
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at_puc_schedule();

-- puc_internal_assessments updated_at
CREATE OR REPLACE FUNCTION public.set_updated_at_puc_internal_assessments()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$;
DROP TRIGGER IF EXISTS trg_puc_internal_assessments_updated_at ON public.puc_internal_assessments;
CREATE TRIGGER trg_puc_internal_assessments_updated_at
    BEFORE UPDATE ON public.puc_internal_assessments
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at_puc_internal_assessments();

-- puc_practical_records updated_at
CREATE OR REPLACE FUNCTION public.set_updated_at_puc_practical_records()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$;
DROP TRIGGER IF EXISTS trg_puc_practical_records_updated_at ON public.puc_practical_records;
CREATE TRIGGER trg_puc_practical_records_updated_at
    BEFORE UPDATE ON public.puc_practical_records
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at_puc_practical_records();

-- puc_board_exam_attempts updated_at
CREATE OR REPLACE FUNCTION public.set_updated_at_puc_board_exam_attempts()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$;
DROP TRIGGER IF EXISTS trg_puc_board_exam_attempts_updated_at ON public.puc_board_exam_attempts;
CREATE TRIGGER trg_puc_board_exam_attempts_updated_at
    BEFORE UPDATE ON public.puc_board_exam_attempts
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at_puc_board_exam_attempts();

-- puc_subject_attendance updated_at
-- Note: trigger on parent table applies to all partitions in PG 13+
CREATE OR REPLACE FUNCTION public.set_updated_at_puc_subject_attendance()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$;
DROP TRIGGER IF EXISTS trg_puc_subject_attendance_updated_at ON public.puc_subject_attendance;
CREATE TRIGGER trg_puc_subject_attendance_updated_at
    BEFORE UPDATE ON public.puc_subject_attendance
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at_puc_subject_attendance();

-- puc_ia_config updated_at
CREATE OR REPLACE FUNCTION public.set_updated_at_puc_ia_config()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$;
DROP TRIGGER IF EXISTS trg_puc_ia_config_updated_at ON public.puc_ia_config;
CREATE TRIGGER trg_puc_ia_config_updated_at
    BEFORE UPDATE ON public.puc_ia_config
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at_puc_ia_config();

-- ============================================================================
-- SECTION 15 — ROW LEVEL SECURITY
--
-- All PUC tables follow the same school isolation pattern used throughout
-- the existing codebase: school_id must match the authenticated user's
-- school_id (from profiles) or the user must be the school's creator.
-- Pattern identical to iso_class_fee_assignments in 20260315100000_*.sql
-- ============================================================================

-- Enable RLS on all PUC tables
ALTER TABLE public.puc_combinations              ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.puc_combination_subjects      ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.puc_student_subjects          ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.puc_subject_offerings         ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.puc_offering_students         ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.puc_schedule                  ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.puc_instructional_sessions    ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.puc_subject_attendance        ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.puc_internal_assessments      ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.puc_practical_records         ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.puc_board_exam_attempts       ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.puc_eligibility_snapshots     ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.puc_ia_config                 ENABLE ROW LEVEL SECURITY;

-- puc_combinations
DROP POLICY IF EXISTS "iso_puc_combinations" ON public.puc_combinations;
CREATE POLICY "iso_puc_combinations" ON public.puc_combinations
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

-- puc_combination_subjects (no school_id; access through combination)
DROP POLICY IF EXISTS "iso_puc_combination_subjects" ON public.puc_combination_subjects;
CREATE POLICY "iso_puc_combination_subjects" ON public.puc_combination_subjects
    USING (
        EXISTS (
            SELECT 1 FROM public.puc_combinations pc
            WHERE pc.id = puc_combination_subjects.combination_id
              AND (
                pc.school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
                OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
              )
        )
    );

-- puc_student_subjects
DROP POLICY IF EXISTS "iso_puc_student_subjects" ON public.puc_student_subjects;
CREATE POLICY "iso_puc_student_subjects" ON public.puc_student_subjects
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

-- puc_subject_offerings
DROP POLICY IF EXISTS "iso_puc_subject_offerings" ON public.puc_subject_offerings;
CREATE POLICY "iso_puc_subject_offerings" ON public.puc_subject_offerings
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

-- puc_offering_students
DROP POLICY IF EXISTS "iso_puc_offering_students" ON public.puc_offering_students;
CREATE POLICY "iso_puc_offering_students" ON public.puc_offering_students
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

-- puc_schedule
DROP POLICY IF EXISTS "iso_puc_schedule" ON public.puc_schedule;
CREATE POLICY "iso_puc_schedule" ON public.puc_schedule
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

-- puc_instructional_sessions
DROP POLICY IF EXISTS "iso_puc_instructional_sessions" ON public.puc_instructional_sessions;
CREATE POLICY "iso_puc_instructional_sessions" ON public.puc_instructional_sessions
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

-- puc_subject_attendance (partitioned — policy on parent applies to all partitions)
DROP POLICY IF EXISTS "iso_puc_subject_attendance" ON public.puc_subject_attendance;
CREATE POLICY "iso_puc_subject_attendance" ON public.puc_subject_attendance
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

-- puc_internal_assessments
DROP POLICY IF EXISTS "iso_puc_internal_assessments" ON public.puc_internal_assessments;
CREATE POLICY "iso_puc_internal_assessments" ON public.puc_internal_assessments
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

-- puc_practical_records
DROP POLICY IF EXISTS "iso_puc_practical_records" ON public.puc_practical_records;
CREATE POLICY "iso_puc_practical_records" ON public.puc_practical_records
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

-- puc_board_exam_attempts
DROP POLICY IF EXISTS "iso_puc_board_exam_attempts" ON public.puc_board_exam_attempts;
CREATE POLICY "iso_puc_board_exam_attempts" ON public.puc_board_exam_attempts
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

-- puc_eligibility_snapshots
DROP POLICY IF EXISTS "iso_puc_eligibility_snapshots" ON public.puc_eligibility_snapshots;
CREATE POLICY "iso_puc_eligibility_snapshots" ON public.puc_eligibility_snapshots
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

-- puc_ia_config
DROP POLICY IF EXISTS "iso_puc_ia_config" ON public.puc_ia_config;
CREATE POLICY "iso_puc_ia_config" ON public.puc_ia_config
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

-- ============================================================================
-- SECTION 16 — GRANTS
-- Match pattern from existing migrations (anon / authenticated / service_role)
-- ============================================================================

DO $$
DECLARE
    t TEXT;
    tables TEXT[] := ARRAY[
        'puc_combinations',
        'puc_combination_subjects',
        'puc_student_subjects',
        'puc_subject_offerings',
        'puc_offering_students',
        'puc_schedule',
        'puc_instructional_sessions',
        'puc_subject_attendance',
        'puc_internal_assessments',
        'puc_practical_records',
        'puc_board_exam_attempts',
        'puc_eligibility_snapshots',
        'puc_ia_config'
    ];
BEGIN
    FOREACH t IN ARRAY tables LOOP
        EXECUTE format('GRANT ALL ON TABLE public.%I TO anon', t);
        EXECUTE format('GRANT ALL ON TABLE public.%I TO authenticated', t);
        EXECUTE format('GRANT ALL ON TABLE public.%I TO service_role', t);
    END LOOP;
END;
$$;

-- Grant sequence permissions for SERIAL/BIGSERIAL columns
DO $$
DECLARE
    seq TEXT;
    seqs TEXT[] := ARRAY[
        'puc_combinations_id_seq',
        'puc_combination_subjects_id_seq',
        'puc_student_subjects_id_seq',
        'puc_subject_offerings_id_seq',
        'puc_offering_students_id_seq',
        'puc_schedule_id_seq',
        'puc_instructional_sessions_id_seq',
        'puc_subject_attendance_id_seq',
        'puc_internal_assessments_id_seq',
        'puc_practical_records_id_seq',
        'puc_board_exam_attempts_id_seq',
        'puc_eligibility_snapshots_id_seq',
        'puc_ia_config_id_seq'
    ];
BEGIN
    FOREACH seq IN ARRAY seqs LOOP
        EXECUTE format('GRANT USAGE, SELECT ON SEQUENCE public.%I TO anon', seq);
        EXECUTE format('GRANT USAGE, SELECT ON SEQUENCE public.%I TO authenticated', seq);
        EXECUTE format('GRANT USAGE, SELECT ON SEQUENCE public.%I TO service_role', seq);
    END LOOP;
END;
$$;

-- ============================================================================
-- SECTION 17 — MODULE REGISTRATION
--
-- Insert 'puc' into the modules table so school_modules can be populated
-- and the require_module('puc') guard works correctly.
-- ON CONFLICT DO NOTHING makes this safe to re-run.
-- ============================================================================

INSERT INTO public.modules (slug, name, description, category, default_enabled)
VALUES (
    'puc',
    'Pre-University College',
    'Karnataka Pre-University College module. Supports 11th & 12th grade with subject combinations, per-subject attendance (75% rule), dynamic internal assessments with soft-lock audit trail, practical compliance, and board exam attempts. Completely isolated from the K–10 timetable solver.',
    'academic',
    true
)
ON CONFLICT (slug) DO UPDATE SET
    name = EXCLUDED.name,
    description = EXCLUDED.description,
    category = EXCLUDED.category,
    default_enabled = EXCLUDED.default_enabled;

COMMENT ON COLUMN public.modules.slug IS
'Unique slug used by require_module() dependency guard in API endpoints.
PUC module slug: ''puc''';

-- ============================================================================
-- SECTION 18 — VERIFICATION BLOCK
-- Raises NOTICE with pass/fail for each table and critical constraint.
-- Updated to verify the new columns/constraints introduced by fixes.
-- ============================================================================

DO $$
DECLARE
    v_combinations              BOOLEAN;
    v_combo_subjects            BOOLEAN;
    v_student_subjects          BOOLEAN;
    v_offerings                 BOOLEAN;
    v_offerings_group_name      BOOLEAN;  -- FIX 2 verification
    v_offerings_group_code      BOOLEAN;  -- FIX 2 verification
    v_offering_students         BOOLEAN;
    v_os_subject_id             BOOLEAN;  -- FIX 3 verification
    v_os_academic_year_id       BOOLEAN;  -- FIX 3 verification
    v_os_unique_constraint      BOOLEAN;  -- FIX 3 verification
    v_schedule                  BOOLEAN;
    v_sessions                  BOOLEAN;
    v_attendance                BOOLEAN;
    v_attendance_cascade_source BOOLEAN;  -- FIX 4 verification
    v_ia                        BOOLEAN;
    v_ia_component_key          BOOLEAN;  -- FIX 1+5 verification
    v_ia_no_is_frozen           BOOLEAN;  -- FIX 1+5 verification (must be FALSE = column absent)
    v_ia_is_locked              BOOLEAN;  -- FIX 1+5 verification
    v_ia_last_modified_by       BOOLEAN;  -- FIX 1+5 verification
    v_ia_change_log             BOOLEAN;  -- FIX 1+5 verification
    v_practical                 BOOLEAN;
    v_board_attempts            BOOLEAN;
    v_eligibility_snaps         BOOLEAN;
    v_ia_config                 BOOLEAN;
    v_ia_config_component_key   BOOLEAN;  -- FIX 6 verification
    v_ia_config_weightage        BOOLEAN;  -- FIX 6 verification
    v_ia_config_no_enum         BOOLEAN;  -- FIX 6 verification (must be FALSE = column absent)
    v_partition_2026_06         BOOLEAN;
    v_partition_2026_12         BOOLEAN;
    v_partition_2027_01         BOOLEAN;
    v_module_registered         BOOLEAN;
    v_enum_part_type            BOOLEAN;
    v_enum_subject_role         BOOLEAN;
    v_enum_attendance_status    BOOLEAN;
    v_enum_ia_component_absent  BOOLEAN;  -- FIX 1 verification (ENUM must NOT exist)
    v_total_marks_generated     BOOLEAN;
    v_attempt_check             BOOLEAN;
BEGIN
    -- Core tables
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_combinations')              INTO v_combinations;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_combination_subjects')      INTO v_combo_subjects;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_student_subjects')          INTO v_student_subjects;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_subject_offerings')         INTO v_offerings;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_offering_students')         INTO v_offering_students;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_schedule')                  INTO v_schedule;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_instructional_sessions')    INTO v_sessions;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_subject_attendance')        INTO v_attendance;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_internal_assessments')      INTO v_ia;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_practical_records')         INTO v_practical;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_board_exam_attempts')       INTO v_board_attempts;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_eligibility_snapshots')     INTO v_eligibility_snaps;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_ia_config')                 INTO v_ia_config;

    -- Partitions
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_subject_attendance_2026_06') INTO v_partition_2026_06;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_subject_attendance_2026_12') INTO v_partition_2026_12;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='puc_subject_attendance_2027_01') INTO v_partition_2027_01;

    -- Module
    SELECT EXISTS (SELECT 1 FROM public.modules WHERE slug = 'puc')                                                                    INTO v_module_registered;

    -- ENUMs
    SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'puc_part_type' AND typnamespace = (SELECT oid FROM pg_namespace WHERE nspname='public'))           INTO v_enum_part_type;
    SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'puc_subject_role' AND typnamespace = (SELECT oid FROM pg_namespace WHERE nspname='public'))        INTO v_enum_subject_role;
    SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'puc_attendance_status' AND typnamespace = (SELECT oid FROM pg_namespace WHERE nspname='public'))   INTO v_enum_attendance_status;
    -- FIX 1: puc_ia_component ENUM must NOT exist
    SELECT NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'puc_ia_component' AND typnamespace = (SELECT oid FROM pg_namespace WHERE nspname='public'))    INTO v_enum_ia_component_absent;

    -- Board exam
    SELECT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema='public' AND table_name='puc_board_exam_attempts'
          AND column_name='total_marks' AND is_generated='ALWAYS'
    ) INTO v_total_marks_generated;
    SELECT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'chk_puc_bea_attempt_number'
          AND conrelid = 'public.puc_board_exam_attempts'::regclass
    ) INTO v_attempt_check;

    -- FIX 2: puc_subject_offerings group columns
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='puc_subject_offerings' AND column_name='group_name') INTO v_offerings_group_name;
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='puc_subject_offerings' AND column_name='group_code') INTO v_offerings_group_code;

    -- FIX 3: puc_offering_students cross-offering uniqueness
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='puc_offering_students' AND column_name='subject_id')       INTO v_os_subject_id;
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='puc_offering_students' AND column_name='academic_year_id') INTO v_os_academic_year_id;
    SELECT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'uq_puc_student_one_offering_per_subject'
          AND conrelid = 'public.puc_offering_students'::regclass
    ) INTO v_os_unique_constraint;

    -- FIX 4: puc_subject_attendance cascade_source
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='puc_subject_attendance' AND column_name='cascade_source') INTO v_attendance_cascade_source;

    -- FIX 1 + 5: puc_internal_assessments columns
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='puc_internal_assessments' AND column_name='component_key')    INTO v_ia_component_key;
    SELECT NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='puc_internal_assessments' AND column_name='is_frozen')    INTO v_ia_no_is_frozen;
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='puc_internal_assessments' AND column_name='is_locked')        INTO v_ia_is_locked;
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='puc_internal_assessments' AND column_name='last_modified_by') INTO v_ia_last_modified_by;
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='puc_internal_assessments' AND column_name='change_log')       INTO v_ia_change_log;

    -- FIX 6: puc_ia_config columns
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='puc_ia_config' AND column_name='component_key') INTO v_ia_config_component_key;
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='puc_ia_config' AND column_name='weightage')     INTO v_ia_config_weightage;
    SELECT NOT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='puc_ia_config' AND column_name='component_type') INTO v_ia_config_no_enum;

    RAISE NOTICE '===== VERIFY: 20260501000000_puc_overlay_phase0_foundation.sql =====';
    RAISE NOTICE '';
    RAISE NOTICE '── ENUM TYPES ────────────────────────────────────────────';
    RAISE NOTICE 'puc_part_type enum exists               : % (expected: true)',  v_enum_part_type;
    RAISE NOTICE 'puc_subject_role enum exists            : % (expected: true)',  v_enum_subject_role;
    RAISE NOTICE 'puc_attendance_status enum exists       : % (expected: true)',  v_enum_attendance_status;
    RAISE NOTICE 'puc_ia_component enum ABSENT [FIX 1]   : % (expected: true)',  v_enum_ia_component_absent;
    RAISE NOTICE '';
    RAISE NOTICE '── CORE TABLES ───────────────────────────────────────────';
    RAISE NOTICE 'puc_combinations table exists           : % (expected: true)',  v_combinations;
    RAISE NOTICE 'puc_combination_subjects table exists   : % (expected: true)',  v_combo_subjects;
    RAISE NOTICE 'puc_student_subjects table exists       : % (expected: true)',  v_student_subjects;
    RAISE NOTICE '';
    RAISE NOTICE '── OFFERING LAYER ────────────────────────────────────────';
    RAISE NOTICE 'puc_subject_offerings table exists      : % (expected: true)',  v_offerings;
    RAISE NOTICE '  .group_name column exists [FIX 2]    : % (expected: true)',  v_offerings_group_name;
    RAISE NOTICE '  .group_code column exists [FIX 2]    : % (expected: true)',  v_offerings_group_code;
    RAISE NOTICE 'puc_offering_students table exists      : % (expected: true)',  v_offering_students;
    RAISE NOTICE '  .subject_id column exists [FIX 3]    : % (expected: true)',  v_os_subject_id;
    RAISE NOTICE '  .academic_year_id column exists [FIX3]: % (expected: true)', v_os_academic_year_id;
    RAISE NOTICE '  UNIQUE(student,subject,year) [FIX 3] : % (expected: true)',  v_os_unique_constraint;
    RAISE NOTICE '';
    RAISE NOTICE '── SCHEDULING + ATTENDANCE ───────────────────────────────';
    RAISE NOTICE 'puc_schedule table exists               : % (expected: true)',  v_schedule;
    RAISE NOTICE 'puc_instructional_sessions exists       : % (expected: true)',  v_sessions;
    RAISE NOTICE 'puc_subject_attendance (parent) exists  : % (expected: true)',  v_attendance;
    RAISE NOTICE '  .cascade_source column exists [FIX 4]: % (expected: true)',  v_attendance_cascade_source;
    RAISE NOTICE 'partition 2026_06 exists                : % (expected: true)',  v_partition_2026_06;
    RAISE NOTICE 'partition 2026_12 exists                : % (expected: true)',  v_partition_2026_12;
    RAISE NOTICE 'partition 2027_01 exists                : % (expected: true)',  v_partition_2027_01;
    RAISE NOTICE '';
    RAISE NOTICE '── INTERNAL ASSESSMENTS [FIX 1 + FIX 5] ─────────────────';
    RAISE NOTICE 'puc_internal_assessments exists         : % (expected: true)',  v_ia;
    RAISE NOTICE '  .component_key VARCHAR(50) exists     : % (expected: true)',  v_ia_component_key;
    RAISE NOTICE '  .is_frozen ABSENT (removed)           : % (expected: true)',  v_ia_no_is_frozen;
    RAISE NOTICE '  .is_locked exists                     : % (expected: true)',  v_ia_is_locked;
    RAISE NOTICE '  .last_modified_by exists              : % (expected: true)',  v_ia_last_modified_by;
    RAISE NOTICE '  .change_log JSONB exists              : % (expected: true)',  v_ia_change_log;
    RAISE NOTICE '';
    RAISE NOTICE '── IA CONFIG [FIX 6] ─────────────────────────────────────';
    RAISE NOTICE 'puc_ia_config exists                    : % (expected: true)',  v_ia_config;
    RAISE NOTICE '  .component_key VARCHAR(50) exists     : % (expected: true)',  v_ia_config_component_key;
    RAISE NOTICE '  .weightage column exists              : % (expected: true)',  v_ia_config_weightage;
    RAISE NOTICE '  .component_type ENUM ABSENT           : % (expected: true)',  v_ia_config_no_enum;
    RAISE NOTICE '';
    RAISE NOTICE '── PRACTICALS + BOARD EXAMS ──────────────────────────────';
    RAISE NOTICE 'puc_practical_records exists            : % (expected: true)',  v_practical;
    RAISE NOTICE 'puc_board_exam_attempts exists          : % (expected: true)',  v_board_attempts;
    RAISE NOTICE 'total_marks is GENERATED column         : % (expected: true)',  v_total_marks_generated;
    RAISE NOTICE 'attempt_number CHECK (1-3) exists       : % (expected: true)',  v_attempt_check;
    RAISE NOTICE '';
    RAISE NOTICE '── CONFIG + MODULE ───────────────────────────────────────';
    RAISE NOTICE 'puc_eligibility_snapshots exists        : % (expected: true)',  v_eligibility_snaps;
    RAISE NOTICE 'puc module registered in modules        : % (expected: true)',  v_module_registered;
    RAISE NOTICE '';
    RAISE NOTICE '===== END VERIFY =====';
END;
$$;

COMMIT;

-- ============================================================================
-- POST-MIGRATION NOTES FOR ENGINEERS
-- ============================================================================
--
-- 1. PARTITION MAINTENANCE
--    Add to partition_maintenance.py for auto-creation of monthly partitions:
--
--      TABLE_CONFIGS = [
--          ...existing entries...,
--          {
--              "parent": "puc_subject_attendance",
--              "partition_col": "attendance_date",
--              "months_ahead": 3,
--          },
--      ]
--
-- 2. INSTITUTION TYPE FLAG
--    Set schools.configuration JSONB at app layer (no schema change needed):
--      { "institution_type": "puc_college" }  or  "hybrid"
--    The is_puc_school(school_config) helper in modules/puc/ reads this.
--
-- 3. MODULE ACTIVATION
--    To enable the PUC module for a school, insert into school_modules:
--      INSERT INTO school_modules (school_id, module_id, enabled, plan)
--      SELECT <school_id>, id, true, 'pro'
--      FROM modules WHERE slug = 'puc'
--      ON CONFLICT DO NOTHING;
--
-- 4. TIMETABLE SOLVER ISOLATION CONFIRMED
--    Tables the solver reads:  classes, class_subjects, teacher_subjects,
--                              timetable_constraint_profiles
--    Tables the solver writes: timetable_solver_jobs, timetable_generated,
--                              timetable_locks, timetable_swap_audit
--    None of the puc_* tables appear in any solver read or write path.
--    PUC subjects are referenced via puc_combination_subjects and
--    puc_student_subjects — NOT via class_subjects. The solver never
--    sees them.
--
-- 5. SERVICE LAYER RESPONSIBILITIES (critical — not enforced by DB)
--
--    a) puc_offering_students INSERT:
--         Always set subject_id = offering.subject_id AND
--         academic_year_id = offering.academic_year_id.
--         The UNIQUE(student_id, subject_id, academic_year_id) constraint
--         depends on these being correctly denormalized.
--
--    b) puc_internal_assessments component_key validation:
--         Before INSERT/UPDATE, verify component_key exists as an active
--         row in puc_ia_config for (school_id, academic_year_id, subject_id).
--         No DB FK enforces this — intentional for flexibility.
--
--    c) puc_internal_assessments is_locked:
--         When is_locked=TRUE, service should:
--           - Require elevated role (e.g., admin) or explicit override flag
--           - Log the override in change_log with "override_locked": true
--           - Proceed with the write (DB does NOT block it)
--
--    d) puc_internal_assessments change_log:
--         On every UPDATE, append to change_log:
--           {"at": now(), "by": current_user_id, "field": "...",
--            "old": <old_value>, "new": <new_value>, "note": "...",
--            "override_locked": <bool>}
--         Use jsonb_array_append or equivalent. Never truncate change_log.
--
--    e) puc_ia_config weightage validation:
--         Before INSERT/UPDATE, verify:
--           SUM(weightage) for (school_id, academic_year_id, subject_id)
--           does not exceed puc_combination_subjects.ia_max_marks (typically 20).
--
--    f) puc_subject_attendance cascade_source:
--         Must be set when is_cascade=TRUE (enforced by DB CHECK constraint).
--         Use descriptive values: 'daily_attendance_bulk', 'import_job',
--         'api_cascade_v1', etc. NULL when is_cascade=FALSE.
--
-- 6. IA TOTAL FORMULA
--    ia_total = MIN(
--        SUM( (ia.marks_obtained / cfg.max_marks) * cfg.weightage )
--            for each component_key in puc_ia_config for this student/subject,
--        puc_combination_subjects.ia_max_marks
--    )
--
-- 7. NEXT MIGRATIONS (Phase M1 onward)
--    20260508000000_puc_overlay_phase1_combinations.sql
--      → CRUD for puc_combinations + puc_combination_subjects
--      → Student enrollment service
--    20260515000000_puc_overlay_phase2_attendance.sql
--      → Attendance marking endpoints
--      → Eligibility computation service
--    20260522000000_puc_overlay_phase3_ia_exams.sql
--      → IA CRUD with soft-lock, audit trail
--      → Board exam attempt + best-of logic
--      → PUC report card generation
-- ============================================================================