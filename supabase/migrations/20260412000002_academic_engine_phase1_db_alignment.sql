-- ============================================================
-- Migration: Academic Engine Phase 1 — DB ↔ Model Alignment
-- File: 20260412000002_academic_engine_phase1_db_alignment.sql
-- Created: 2026-04-12
-- Depends on: 20260412000001_academic_engine_phase0.sql
-- ============================================================
-- PURPOSE:
--   Align the live database with the finalized SQLAlchemy models.
--   This migration ONLY adds missing structures; it never drops
--   or modifies existing working objects.
--
-- WHAT IT DOES:
--   1. Extension: btree_gist (for exclusion constraint)
--   2. Enum: add GRADE_POINTS to grading_mode_enum
--   3. Table: foundational_skill_entries (new)
--   4. Table: assessment_plan_assignments (new)
--   5. Indexes: partial unique indexes on marks
--   6. Indexes: additional indexes on subject_exam_components
--   7. Indexes: additional indexes on class_assessment_config
--   8. Constraint: exclusion constraint on class_assessment_config
--   9. Constraint: CHECK on marks entry_mode + marks_validity
--  10. Triggers + RLS on new tables
--  11. Verification
--
-- SAFETY:
--   Every operation is idempotent and guarded with IF NOT EXISTS,
--   catalog checks, or EXCEPTION handlers.
-- ============================================================

-- ============================================================
-- SECTION 0: PRE-TRANSACTION ENUM UPDATE
-- ============================================================
-- ALTER TYPE ... ADD VALUE cannot run inside a transaction block.
-- Must execute before BEGIN.
-- ============================================================

DO $$ BEGIN
  IF EXISTS (SELECT 1 FROM pg_type WHERE typname = 'grading_mode_enum' AND typnamespace = 'public'::regnamespace) THEN
    BEGIN
      ALTER TYPE public.grading_mode_enum ADD VALUE IF NOT EXISTS 'GRADE_POINTS';
    EXCEPTION WHEN duplicate_object THEN
      NULL;
    END;
    RAISE NOTICE 'grading_mode_enum: GRADE_POINTS ensured';
  ELSE
    RAISE NOTICE 'grading_mode_enum does not exist — skipping ADD VALUE (Phase 0 may not have run)';
  END IF;
END $$;

BEGIN;

-- ============================================================
-- SECTION 1: EXTENSIONS
-- ============================================================

CREATE EXTENSION IF NOT EXISTS btree_gist;

-- ============================================================
-- SECTION 2: TABLE — foundational_skill_entries
-- ============================================================
-- Pre-primary skill-based assessment (Nursery–UKG, optionally Class 1–2).
-- Uses VARCHAR rating with CHECK constraint (not a DB enum)
-- to support flexible school-specific skill rating schemes.
-- ============================================================

CREATE TABLE IF NOT EXISTS public.foundational_skill_entries (
  id                SERIAL          PRIMARY KEY,
  school_id         INTEGER         NOT NULL REFERENCES public.schools(school_id) ON DELETE CASCADE,
  student_id        INTEGER         NOT NULL REFERENCES public.students(student_id) ON DELETE CASCADE,
  academic_year_id  INTEGER         NOT NULL REFERENCES public.academic_years(id) ON DELETE CASCADE,
  exam_id           BIGINT          DEFAULT NULL REFERENCES public.exams(id) ON DELETE SET NULL,
  class_id          INTEGER         DEFAULT NULL REFERENCES public.classes(class_id) ON DELETE SET NULL,
  skill_domain      VARCHAR(150)    NOT NULL,
  skill_name        VARCHAR(255)    NOT NULL,
  rating            VARCHAR(32)     NOT NULL
    CHECK (rating IN (
      'achieved', 'in_progress', 'not_yet',
      'excellent', 'good', 'satisfactory', 'needs_improvement'
    )),
  teacher_remarks   TEXT            DEFAULT NULL,
  created_at        TIMESTAMPTZ     DEFAULT NOW(),
  updated_at        TIMESTAMPTZ     DEFAULT NOW(),

  CONSTRAINT uq_fse_student_exam_domain_skill
    UNIQUE (student_id, exam_id, skill_domain, skill_name)
);

COMMENT ON TABLE public.foundational_skill_entries IS
  'Skill-based assessment for pre-primary students (Nursery–UKG, optionally Class 1–2).
   NEP 2020 / CBSE mandate no marks or grades for these levels.
   Each row = one teacher rating of one specific skill for one student per assessment period.
   rating uses VARCHAR + CHECK (not DB enum) for flexibility.';

-- ============================================================
-- SECTION 3: TABLE — assessment_plan_assignments
-- ============================================================
-- Records which assessment plan preset a school uses for a given
-- academic year. Snapshot of the config at time of assignment.
-- ============================================================

CREATE TABLE IF NOT EXISTS public.assessment_plan_assignments (
  id                SERIAL          PRIMARY KEY,
  school_id         INTEGER         NOT NULL REFERENCES public.schools(school_id) ON DELETE CASCADE,
  academic_year_id  INTEGER         NOT NULL REFERENCES public.academic_years(id) ON DELETE CASCADE,
  preset_code       VARCHAR(100)    NOT NULL,
  plan_name         VARCHAR(255)    NOT NULL,
  aggregation_enabled BOOLEAN       NOT NULL DEFAULT TRUE,
  snapshot_config   JSONB           NOT NULL DEFAULT '{}',
  applied_by        UUID            DEFAULT NULL REFERENCES public.profiles(user_id),
  applied_at        TIMESTAMPTZ     DEFAULT NOW(),
  is_active         BOOLEAN         NOT NULL DEFAULT TRUE,
  created_at        TIMESTAMPTZ     DEFAULT NOW(),

  CONSTRAINT uq_assessment_plan_school_year
    UNIQUE (school_id, academic_year_id)
);

COMMENT ON TABLE public.assessment_plan_assignments IS
  'Records which assessment plan preset (e.g. cbse_cce, cbse_two_term) a school
   uses for a given academic year. snapshot_config stores the exact exam type
   configuration as JSONB at the time of assignment.';

-- ============================================================
-- SECTION 4: MARKS — Partial Unique Indexes
-- ============================================================
-- The model defines two partial unique indexes:
--   1. uq_marks_student_exam_subject_total:
--        (student_id, exam_id, subject_id) WHERE component_id IS NULL
--        → enforces one TOTAL mark row per student+exam+subject
--   2. uq_marks_student_exam_subject_component_row:
--        (student_id, exam_id, subject_id, component_id) WHERE component_id IS NOT NULL
--        → enforces one mark per student+exam+subject+component
--
-- Phase 0 created a full (non-partial) 4-col unique index:
--   uq_marks_student_exam_subject_component
-- That index is kept (it doesn't conflict) but these partial
-- indexes provide stronger guarantees.
-- ============================================================

CREATE UNIQUE INDEX IF NOT EXISTS uq_marks_student_exam_subject_total
  ON public.marks (student_id, exam_id, subject_id)
  WHERE component_id IS NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_marks_student_exam_subject_component_row
  ON public.marks (student_id, exam_id, subject_id, component_id)
  WHERE component_id IS NOT NULL;

-- Additional marks indexes from model
CREATE INDEX IF NOT EXISTS idx_marks_report_card
  ON public.marks (student_id, exam_id);

CREATE INDEX IF NOT EXISTS idx_marks_subject_analysis
  ON public.marks (school_id, subject_id, exam_id);

-- ============================================================
-- SECTION 5: MARKS — CHECK Constraints
-- ============================================================
-- The model defines two CHECK constraints. Add them if not present.
-- ============================================================

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'check_marks_validity'
      AND conrelid = 'public.marks'::regclass
  ) THEN
    ALTER TABLE public.marks
      ADD CONSTRAINT check_marks_validity CHECK (marks_obtained <= max_marks);
    RAISE NOTICE 'Added CHECK constraint: check_marks_validity on marks';
  ELSE
    RAISE NOTICE 'CHECK constraint check_marks_validity already exists — skipping';
  END IF;
END $$;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'marks_entry_mode_check'
      AND conrelid = 'public.marks'::regclass
  ) THEN
    ALTER TABLE public.marks
      ADD CONSTRAINT marks_entry_mode_check
        CHECK (entry_mode IN ('manual', 'bulk_upload', 'objective_exam'));
    RAISE NOTICE 'Added CHECK constraint: marks_entry_mode_check on marks';
  ELSE
    RAISE NOTICE 'CHECK constraint marks_entry_mode_check already exists — skipping';
  END IF;
END $$;

-- ============================================================
-- SECTION 6: SUBJECT_EXAM_COMPONENTS — Additional Indexes
-- ============================================================
-- Model defines idx_sec_school_subject_exam_type which Phase 0 didn't create.
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_sec_school_subject_exam_type
  ON public.subject_exam_components (school_id, subject_id, exam_type_id);

-- ============================================================
-- SECTION 7: CLASS_ASSESSMENT_CONFIG — Additional Indexes
-- ============================================================
-- Model defines idx_cac_class_subject_exam which Phase 0 didn't create.
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_cac_class_subject_exam
  ON public.class_assessment_config (class_id, subject_id, exam_type_id);

-- ============================================================
-- SECTION 8: CLASS_ASSESSMENT_CONFIG — Partial Unique Index
-- ============================================================
-- Model defines a partial unique index for "default" (global) configs:
--   uq_cac_grade_default: (school_id, academic_year_id, grade_level_min, grade_level_max)
--   WHERE class_id IS NULL AND exam_type_id IS NULL AND subject_id IS NULL
-- This prevents duplicate global configs for the same grade range.
-- ============================================================

CREATE UNIQUE INDEX IF NOT EXISTS uq_cac_grade_default
  ON public.class_assessment_config (school_id, academic_year_id, grade_level_min, grade_level_max)
  WHERE class_id IS NULL AND exam_type_id IS NULL AND subject_id IS NULL;

-- ============================================================
-- SECTION 9: CLASS_ASSESSMENT_CONFIG — Exclusion Constraint
-- ============================================================
-- Prevents overlapping grade ranges for global (default) configs
-- within the same school+year. Requires btree_gist extension.
-- ============================================================

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'excl_cac_global_grade_range'
      AND conrelid = 'public.class_assessment_config'::regclass
  ) THEN
    ALTER TABLE public.class_assessment_config
      ADD CONSTRAINT excl_cac_global_grade_range
        EXCLUDE USING gist (
          school_id WITH =,
          academic_year_id WITH =,
          int4range(grade_level_min, grade_level_max, '[]') WITH &&
        )
        WHERE (class_id IS NULL AND exam_type_id IS NULL AND subject_id IS NULL);
    RAISE NOTICE 'Added exclusion constraint: excl_cac_global_grade_range on class_assessment_config';
  ELSE
    RAISE NOTICE 'Exclusion constraint excl_cac_global_grade_range already exists — skipping';
  END IF;
END $$;

-- ============================================================
-- SECTION 10: FOUNDATIONAL_SKILL_ENTRIES — Indexes
-- ============================================================

CREATE INDEX IF NOT EXISTS idx_fse_student_exam
  ON public.foundational_skill_entries (student_id, exam_id);

CREATE INDEX IF NOT EXISTS idx_fse_school_year
  ON public.foundational_skill_entries (school_id, academic_year_id);

CREATE INDEX IF NOT EXISTS idx_fse_class_id
  ON public.foundational_skill_entries (class_id)
  WHERE class_id IS NOT NULL;

-- ============================================================
-- SECTION 11: TRIGGERS (updated_at) on new tables
-- ============================================================

DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.tables
             WHERE table_schema='public' AND table_name='foundational_skill_entries')
     AND NOT EXISTS (
       SELECT 1 FROM pg_trigger
       WHERE tgname = 'trg_fse_updated_at'
         AND tgrelid = 'public.foundational_skill_entries'::regclass
     )
  THEN
    CREATE TRIGGER trg_fse_updated_at
      BEFORE UPDATE ON public.foundational_skill_entries
      FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();
    RAISE NOTICE 'Created trigger trg_fse_updated_at on foundational_skill_entries';
  ELSE
    RAISE NOTICE 'Trigger trg_fse_updated_at already exists or table missing — skipping';
  END IF;
END $$;

-- assessment_plan_assignments has no updated_at column — no trigger needed

-- ============================================================
-- SECTION 12: RLS on new tables
-- ============================================================

-- foundational_skill_entries
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.tables
             WHERE table_schema='public' AND table_name='foundational_skill_entries') THEN
    ALTER TABLE public.foundational_skill_entries ENABLE ROW LEVEL SECURITY;

    IF NOT EXISTS (
      SELECT 1 FROM pg_policies
      WHERE tablename = 'foundational_skill_entries' AND policyname = 'rls_fse_school_isolation'
    ) THEN
      CREATE POLICY rls_fse_school_isolation ON public.foundational_skill_entries
        FOR ALL
        USING (
          school_id = (current_setting('app.current_school_id', TRUE))::INTEGER
          OR public.has_school_access(school_id)
        );
      RAISE NOTICE 'Created RLS policy on foundational_skill_entries';
    END IF;
  END IF;
END $$;

-- assessment_plan_assignments
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM information_schema.tables
             WHERE table_schema='public' AND table_name='assessment_plan_assignments') THEN
    ALTER TABLE public.assessment_plan_assignments ENABLE ROW LEVEL SECURITY;

    IF NOT EXISTS (
      SELECT 1 FROM pg_policies
      WHERE tablename = 'assessment_plan_assignments' AND policyname = 'rls_apa_school_isolation'
    ) THEN
      CREATE POLICY rls_apa_school_isolation ON public.assessment_plan_assignments
        FOR ALL
        USING (
          school_id = (current_setting('app.current_school_id', TRUE))::INTEGER
          OR public.has_school_access(school_id)
        );
      RAISE NOTICE 'Created RLS policy on assessment_plan_assignments';
    END IF;
  END IF;
END $$;

-- ============================================================
-- SECTION 13: VERIFICATION
-- ============================================================

DO $$
DECLARE
  -- Enum value
  v_gp_exists       BOOLEAN;
  -- Tables
  v_t_fse           BOOLEAN;
  v_t_apa           BOOLEAN;
  -- Marks partial indexes
  v_i_total         BOOLEAN;
  v_i_component     BOOLEAN;
  v_i_report_card   BOOLEAN;
  v_i_subj_analysis BOOLEAN;
  -- Marks constraints
  v_c_validity      BOOLEAN;
  v_c_entry_mode    BOOLEAN;
  -- SEC index
  v_i_sec_composite BOOLEAN;
  -- CAC
  v_i_cac_cse       BOOLEAN;
  v_i_cac_default   BOOLEAN;
  v_c_excl          BOOLEAN;
  -- FSE indexes
  v_i_fse_se        BOOLEAN;
  v_i_fse_sy        BOOLEAN;
  -- RLS
  v_rls_fse         BOOLEAN;
  v_rls_apa         BOOLEAN;
  -- Trigger
  v_trg_fse         BOOLEAN;
  -- Extension
  v_ext_gist        BOOLEAN;
BEGIN
  -- GRADE_POINTS enum value
  SELECT EXISTS (
    SELECT 1 FROM pg_enum e
    JOIN pg_type t ON t.oid = e.enumtypid
    WHERE t.typname = 'grading_mode_enum' AND e.enumlabel = 'GRADE_POINTS'
  ) INTO v_gp_exists;

  -- Tables
  SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='foundational_skill_entries') INTO v_t_fse;
  SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='assessment_plan_assignments') INTO v_t_apa;

  -- Marks partial indexes
  SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND tablename='marks' AND indexname='uq_marks_student_exam_subject_total')         INTO v_i_total;
  SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND tablename='marks' AND indexname='uq_marks_student_exam_subject_component_row') INTO v_i_component;
  SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND tablename='marks' AND indexname='idx_marks_report_card')                       INTO v_i_report_card;
  SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND tablename='marks' AND indexname='idx_marks_subject_analysis')                  INTO v_i_subj_analysis;

  -- Marks constraints
  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='check_marks_validity' AND conrelid='public.marks'::regclass) INTO v_c_validity;
  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='marks_entry_mode_check' AND conrelid='public.marks'::regclass) INTO v_c_entry_mode;

  -- SEC composite index
  SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND tablename='subject_exam_components' AND indexname='idx_sec_school_subject_exam_type') INTO v_i_sec_composite;

  -- CAC
  SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND tablename='class_assessment_config' AND indexname='idx_cac_class_subject_exam') INTO v_i_cac_cse;
  SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND tablename='class_assessment_config' AND indexname='uq_cac_grade_default')      INTO v_i_cac_default;
  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname='excl_cac_global_grade_range' AND conrelid='public.class_assessment_config'::regclass)      INTO v_c_excl;

  -- FSE indexes
  SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND tablename='foundational_skill_entries' AND indexname='idx_fse_student_exam') INTO v_i_fse_se;
  SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND tablename='foundational_skill_entries' AND indexname='idx_fse_school_year')  INTO v_i_fse_sy;

  -- RLS
  SELECT EXISTS (SELECT 1 FROM pg_policies WHERE tablename='foundational_skill_entries' AND policyname='rls_fse_school_isolation') INTO v_rls_fse;
  SELECT EXISTS (SELECT 1 FROM pg_policies WHERE tablename='assessment_plan_assignments' AND policyname='rls_apa_school_isolation') INTO v_rls_apa;

  -- Trigger
  v_trg_fse := FALSE;
  IF v_t_fse THEN
    SELECT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname='trg_fse_updated_at' AND tgrelid='public.foundational_skill_entries'::regclass) INTO v_trg_fse;
  END IF;

  -- Extension
  SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'btree_gist') INTO v_ext_gist;

  RAISE NOTICE '';
  RAISE NOTICE '================================================================';
  RAISE NOTICE 'VERIFY: 20260412000002_academic_engine_phase1_db_alignment.sql';
  RAISE NOTICE '================================================================';
  RAISE NOTICE '';
  RAISE NOTICE '--- EXTENSION ---';
  RAISE NOTICE 'btree_gist                   : % (expected true)', v_ext_gist;
  RAISE NOTICE '';
  RAISE NOTICE '--- ENUM ---';
  RAISE NOTICE 'grading_mode_enum.GRADE_POINTS: % (expected true)', v_gp_exists;
  RAISE NOTICE '';
  RAISE NOTICE '--- NEW TABLES ---';
  RAISE NOTICE 'foundational_skill_entries    : % (expected true)', v_t_fse;
  RAISE NOTICE 'assessment_plan_assignments   : % (expected true)', v_t_apa;
  RAISE NOTICE '';
  RAISE NOTICE '--- MARKS INDEXES ---';
  RAISE NOTICE 'uq_marks_student_exam_subject_total         : % (expected true)', v_i_total;
  RAISE NOTICE 'uq_marks_student_exam_subject_component_row : % (expected true)', v_i_component;
  RAISE NOTICE 'idx_marks_report_card                       : % (expected true)', v_i_report_card;
  RAISE NOTICE 'idx_marks_subject_analysis                  : % (expected true)', v_i_subj_analysis;
  RAISE NOTICE '';
  RAISE NOTICE '--- MARKS CONSTRAINTS ---';
  RAISE NOTICE 'check_marks_validity          : % (expected true)', v_c_validity;
  RAISE NOTICE 'marks_entry_mode_check        : % (expected true)', v_c_entry_mode;
  RAISE NOTICE '';
  RAISE NOTICE '--- SUBJECT_EXAM_COMPONENTS INDEXES ---';
  RAISE NOTICE 'idx_sec_school_subject_exam_type: % (expected true)', v_i_sec_composite;
  RAISE NOTICE '';
  RAISE NOTICE '--- CLASS_ASSESSMENT_CONFIG ---';
  RAISE NOTICE 'idx_cac_class_subject_exam    : % (expected true)', v_i_cac_cse;
  RAISE NOTICE 'uq_cac_grade_default (partial): % (expected true)', v_i_cac_default;
  RAISE NOTICE 'excl_cac_global_grade_range   : % (expected true)', v_c_excl;
  RAISE NOTICE '';
  RAISE NOTICE '--- FOUNDATIONAL_SKILL_ENTRIES ---';
  RAISE NOTICE 'idx_fse_student_exam          : % (expected true)', v_i_fse_se;
  RAISE NOTICE 'idx_fse_school_year           : % (expected true)', v_i_fse_sy;
  RAISE NOTICE 'trg_fse_updated_at            : % (expected true)', v_trg_fse;
  RAISE NOTICE 'rls_fse_school_isolation      : % (expected true)', v_rls_fse;
  RAISE NOTICE '';
  RAISE NOTICE '--- ASSESSMENT_PLAN_ASSIGNMENTS ---';
  RAISE NOTICE 'rls_apa_school_isolation      : % (expected true)', v_rls_apa;
  RAISE NOTICE '';
  RAISE NOTICE '================================================================';
  RAISE NOTICE 'Phase 1 alignment verification complete.';
  RAISE NOTICE '================================================================';
END $$;

COMMIT;
