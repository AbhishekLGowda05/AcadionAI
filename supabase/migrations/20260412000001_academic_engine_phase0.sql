-- ============================================================
-- Migration: Academic Engine Phase 0 Foundation v3 (FINAL)
-- File: 20260412000002_academic_engine_phase0_final.sql
-- Created: 2026-04-12
-- ============================================================
-- PRODUCTION FACTS (from live DB inspection):
--   - marks unique enforced via INDEX (not constraint):
--       "unique_student_exam_subject" ON marks(student_id, exam_id, subject_id)
--   - audit_trigger reads school_id directly from NEW/OLD row JSON
--       → all new tables MUST have school_id column on the row
--   - update_updated_at_column() function exists and is confirmed
--   - classes.grade_level_check currently: (grade_level >= 1 AND grade_level <= 12)
--       → our grade range columns use -2..12 but we do NOT touch classes table here
--   - No existing enums from Section 10 conflict with our new enum names
--   - RLS pattern: tables use current_setting('app.current_school_id') or has_school_access()
--       → new tables get RLS enabled with same pattern
-- ============================================================
-- EXECUTION ORDER:
--   1. Enums
--   2. subject_exam_components (referenced by marks FK)
--   3. class_assessment_config
--   4. exam_subject_scope
--   5. ALTER marks: add component_id, drop old unique INDEX, add new unique INDEX
--   6. ALTER exam_types: add 3 new columns
--   7. ALTER report_card_templates: add new columns
--   8. Triggers (updated_at) on new tables
--   9. RLS on new tables
--  10. Indexes
--  11. Verification
-- ============================================================
DO $$
DECLARE
  v_con_name TEXT;
BEGIN
  -- Find UNIQUE constraint on marks for (student_id, exam_id, subject_id)
  SELECT tc.constraint_name INTO v_con_name
  FROM information_schema.table_constraints tc
  JOIN information_schema.key_column_usage kcu
    ON tc.constraint_name = kcu.constraint_name
  WHERE tc.table_name = 'marks'
    AND tc.constraint_type = 'UNIQUE'
  GROUP BY tc.constraint_name
  HAVING COUNT(*) = 3
     AND BOOL_AND(kcu.column_name IN ('student_id', 'exam_id', 'subject_id'));

  IF v_con_name IS NOT NULL THEN
    EXECUTE format('ALTER TABLE public.marks DROP CONSTRAINT %I', v_con_name);
    RAISE NOTICE 'Dropped constraint: %', v_con_name;
  ELSE
    RAISE NOTICE 'No matching UNIQUE constraint found. Skipping.';
  END IF;
END $$;
BEGIN;

-- ============================================================
-- SECTION 1: ENUMS
-- ============================================================

-- component_type_enum
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'component_type_enum' AND typnamespace = 'public'::regnamespace) THEN
    CREATE TYPE public.component_type_enum AS ENUM (
      'theory', 'practical', 'internal', 'project',
      'oral', 'portfolio', 'activity', 'other'
    );
  ELSE
    BEGIN ALTER TYPE public.component_type_enum ADD VALUE IF NOT EXISTS 'theory';     EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.component_type_enum ADD VALUE IF NOT EXISTS 'practical';  EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.component_type_enum ADD VALUE IF NOT EXISTS 'internal';   EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.component_type_enum ADD VALUE IF NOT EXISTS 'project';    EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.component_type_enum ADD VALUE IF NOT EXISTS 'oral';       EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.component_type_enum ADD VALUE IF NOT EXISTS 'portfolio';  EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.component_type_enum ADD VALUE IF NOT EXISTS 'activity';   EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.component_type_enum ADD VALUE IF NOT EXISTS 'other';      EXCEPTION WHEN duplicate_object THEN NULL; END;
  END IF;
END $$;

-- aggregation_strategy_enum
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'aggregation_strategy_enum' AND typnamespace = 'public'::regnamespace) THEN
    CREATE TYPE public.aggregation_strategy_enum AS ENUM (
      'SUM', 'WEIGHTED', 'BEST_OF', 'AVERAGE', 'FORMULA'
    );
  ELSE
    BEGIN ALTER TYPE public.aggregation_strategy_enum ADD VALUE IF NOT EXISTS 'SUM';      EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.aggregation_strategy_enum ADD VALUE IF NOT EXISTS 'WEIGHTED'; EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.aggregation_strategy_enum ADD VALUE IF NOT EXISTS 'BEST_OF';  EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.aggregation_strategy_enum ADD VALUE IF NOT EXISTS 'AVERAGE';  EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.aggregation_strategy_enum ADD VALUE IF NOT EXISTS 'FORMULA';  EXCEPTION WHEN duplicate_object THEN NULL; END;
  END IF;
END $$;

-- grading_mode_enum
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'grading_mode_enum' AND typnamespace = 'public'::regnamespace) THEN
    CREATE TYPE public.grading_mode_enum AS ENUM (
      'MARKS', 'GRADES', 'HYBRID', 'RUBRIC'
    );
  ELSE
    BEGIN ALTER TYPE public.grading_mode_enum ADD VALUE IF NOT EXISTS 'MARKS';  EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.grading_mode_enum ADD VALUE IF NOT EXISTS 'GRADES'; EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.grading_mode_enum ADD VALUE IF NOT EXISTS 'HYBRID'; EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.grading_mode_enum ADD VALUE IF NOT EXISTS 'RUBRIC'; EXCEPTION WHEN duplicate_object THEN NULL; END;
  END IF;
END $$;

-- assessment_category_type
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'assessment_category_type' AND typnamespace = 'public'::regnamespace) THEN
    CREATE TYPE public.assessment_category_type AS ENUM (
      'formative', 'summative', 'unit_test', 'practical', 'other'
    );
  ELSE
    BEGIN ALTER TYPE public.assessment_category_type ADD VALUE IF NOT EXISTS 'formative';  EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.assessment_category_type ADD VALUE IF NOT EXISTS 'summative';  EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.assessment_category_type ADD VALUE IF NOT EXISTS 'unit_test';  EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.assessment_category_type ADD VALUE IF NOT EXISTS 'practical';  EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.assessment_category_type ADD VALUE IF NOT EXISTS 'other';      EXCEPTION WHEN duplicate_object THEN NULL; END;
  END IF;
END $$;

-- skill_rating_type
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'skill_rating_type' AND typnamespace = 'public'::regnamespace) THEN
    CREATE TYPE public.skill_rating_type AS ENUM ('A', 'B', 'C', 'D', 'E');
  ELSE
    BEGIN ALTER TYPE public.skill_rating_type ADD VALUE IF NOT EXISTS 'A'; EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.skill_rating_type ADD VALUE IF NOT EXISTS 'B'; EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.skill_rating_type ADD VALUE IF NOT EXISTS 'C'; EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.skill_rating_type ADD VALUE IF NOT EXISTS 'D'; EXCEPTION WHEN duplicate_object THEN NULL; END;
    BEGIN ALTER TYPE public.skill_rating_type ADD VALUE IF NOT EXISTS 'E'; EXCEPTION WHEN duplicate_object THEN NULL; END;
  END IF;
END $$;

-- ============================================================
-- SECTION 2: TABLE subject_exam_components
-- ============================================================
-- Semantics:
--   component_type_id = NULL → applies to ALL exam types for this subject+grade
--   NULL component_id on marks → simple total mark (legacy backward compat)
--   When component_id IS NULL on mark: treat as single unbreakdown mark
-- Grade range: -2=Nursery, -1=LKG, 0=UKG, 1-12=Class 1-12
-- (grade_level_min/max allow -2..12 even though classes.grade_level is still 1..12
--  because these configs will be used when/if that constraint is relaxed)
-- ============================================================

CREATE TABLE IF NOT EXISTS public.subject_exam_components (
  id                    SERIAL          PRIMARY KEY,
  school_id             INTEGER         NOT NULL REFERENCES public.schools(school_id) ON DELETE CASCADE,
  subject_id            INTEGER         NOT NULL REFERENCES public.subjects(subject_id) ON DELETE CASCADE,
  -- NULL = applies to all exam types for this subject+grade range
  exam_type_id          BIGINT          DEFAULT NULL REFERENCES public.exam_types(exam_type_id) ON DELETE CASCADE,
  component_name        VARCHAR(100)    NOT NULL,
  component_type        public.component_type_enum NOT NULL DEFAULT 'theory',
  -- marks breakdown
  max_marks             NUMERIC(6,2)    NOT NULL DEFAULT 100 CHECK (max_marks > 0),
  min_passing_marks     NUMERIC(6,2)    DEFAULT NULL,
  -- weightage: % contribution to subject total; NULL = use max_marks ratio
  weightage             NUMERIC(5,2)    DEFAULT NULL CHECK (weightage IS NULL OR (weightage >= 0 AND weightage <= 100)),
  -- how this component's marks contribute to aggregate
  calculation_type      public.aggregation_strategy_enum NOT NULL DEFAULT 'SUM',
  -- grade range (-2..12)
  grade_level_min       SMALLINT        NOT NULL DEFAULT 1  CHECK (grade_level_min >= -2 AND grade_level_min <= 12),
  grade_level_max       SMALLINT        NOT NULL DEFAULT 12 CHECK (grade_level_max >= -2 AND grade_level_max <= 12),
  -- display
  display_order         SMALLINT        NOT NULL DEFAULT 0,
  is_external_examiner  BOOLEAN         NOT NULL DEFAULT FALSE,
  is_mandatory          BOOLEAN         NOT NULL DEFAULT TRUE,
  is_active             BOOLEAN         NOT NULL DEFAULT TRUE,
  created_at            TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
  updated_at            TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_sec_grade_range      CHECK (grade_level_min <= grade_level_max),
  CONSTRAINT chk_sec_passing_lte_max  CHECK (min_passing_marks IS NULL OR min_passing_marks <= max_marks),
  CONSTRAINT uq_sec_school_subj_et_grade_comp
    UNIQUE (school_id, subject_id, exam_type_id, grade_level_min, grade_level_max, component_name)
);

COMMENT ON TABLE public.subject_exam_components IS
  'Sub-components (Theory/Practical/Internal) of a subject per exam_type and grade range.
   NULL exam_type_id = applies to all exam types.
   NULL component_id on marks = legacy simple mark (backward compatible).
   Grade: -2=Nursery,-1=LKG,0=UKG,1-12=Class 1-12.';

-- ============================================================
-- SECTION 3: TABLE class_assessment_config
-- ============================================================
-- Priority resolution rule (enforced in application layer):
--   Higher priority value = wins. Resolution order:
--   (class_id+subject_id+exam_type_id) > (class_id+exam_type_id) >
--   (class_id+subject_id) > (class_id) > (grade_range+subject_id) >
--   (grade_range+exam_type_id) > (grade_range) = global
--   Use priority column to express this explicitly.
-- ============================================================

CREATE TABLE IF NOT EXISTS public.class_assessment_config (
  id                     SERIAL          PRIMARY KEY,
  school_id              INTEGER         NOT NULL REFERENCES public.schools(school_id) ON DELETE CASCADE,
  academic_year_id       INTEGER         NOT NULL REFERENCES public.academic_years(id) ON DELETE CASCADE,
  -- Scope: NULL = applies to all; set for specific overrides
  class_id               INTEGER         DEFAULT NULL REFERENCES public.classes(class_id) ON DELETE CASCADE,
  exam_type_id           BIGINT          DEFAULT NULL REFERENCES public.exam_types(exam_type_id) ON DELETE SET NULL,
  subject_id             INTEGER         DEFAULT NULL REFERENCES public.subjects(subject_id) ON DELETE CASCADE,
  -- Grade range (-2..12); used when class_id IS NULL for range-based global configs
  grade_level_min        SMALLINT        NOT NULL CHECK (grade_level_min >= -2 AND grade_level_min <= 12),
  grade_level_max        SMALLINT        NOT NULL CHECK (grade_level_max >= -2 AND grade_level_max <= 12),
  -- Human-readable label for this group (e.g. "Pre-Primary", "Middle School")
  group_label            VARCHAR(100)    NOT NULL DEFAULT '',
  -- CRITICAL: priority for precedence resolution
  -- Higher value = more specific = wins over lower priority configs
  -- Suggested values: global=0, grade-range=10, class=20, class+examtype=30, class+subject=40, class+examtype+subject=50
  priority               SMALLINT        NOT NULL DEFAULT 0,
  -- How component/exam marks are aggregated to subject/annual total
  aggregation_strategy   public.aggregation_strategy_enum NOT NULL DEFAULT 'SUM',
  -- How results are displayed on report cards for this group
  grading_mode           public.grading_mode_enum NOT NULL DEFAULT 'MARKS',
  grading_scale_id       INTEGER         DEFAULT NULL REFERENCES public.grading_scales(id) ON DELETE SET NULL,
  -- Display flags
  show_marks_to_parent   BOOLEAN         NOT NULL DEFAULT TRUE,
  show_rank              BOOLEAN         NOT NULL DEFAULT FALSE,
  show_grade_point       BOOLEAN         NOT NULL DEFAULT FALSE,
  show_percentile        BOOLEAN         NOT NULL DEFAULT FALSE,
  -- Content flags
  include_co_scholastic  BOOLEAN         NOT NULL DEFAULT TRUE,
  allow_manual_override  BOOLEAN         NOT NULL DEFAULT FALSE,
  -- TRUE = each exam is standalone (SA1/SA2 independent); FALSE = cumulative annual aggregation
  independent_exams      BOOLEAN         NOT NULL DEFAULT FALSE,
  -- JSONB for future FORMULA strategy rules
  formula_config         JSONB           DEFAULT NULL,
  is_active              BOOLEAN         NOT NULL DEFAULT TRUE,
  created_at             TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
  updated_at             TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

  CONSTRAINT chk_cac_grade_range CHECK (grade_level_min <= grade_level_max),
  -- Unique: one config per exact scope combination (NULLs treated as distinct → allows global + specific to coexist)
  CONSTRAINT uq_cac_scope
    UNIQUE (school_id, academic_year_id, grade_level_min, grade_level_max, class_id, exam_type_id, subject_id)
);

COMMENT ON TABLE public.class_assessment_config IS
  'Core customization: HOW results are calculated and displayed per class group.
   PRIORITY RULE: higher priority value wins. App must resolve by selecting MAX(priority) matching config.
   Scope: class_id/exam_type_id/subject_id NULL = broader/global rule.
   grade_level_min/max: -2=Nursery,-1=LKG,0=UKG,1-12=Class 1-12.';

-- ============================================================
-- SECTION 4: TABLE exam_subject_scope
-- ============================================================

CREATE TABLE IF NOT EXISTS public.exam_subject_scope (
  id                  BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  school_id           INTEGER       NOT NULL REFERENCES public.schools(school_id) ON DELETE CASCADE,
  academic_year_id    INTEGER       NOT NULL REFERENCES public.academic_years(id) ON DELETE CASCADE,
  exam_id             BIGINT        NOT NULL REFERENCES public.exams(id) ON DELETE CASCADE,
  class_id            INTEGER       NOT NULL REFERENCES public.classes(class_id) ON DELETE CASCADE,
  subject_id          INTEGER       NOT NULL REFERENCES public.subjects(subject_id) ON DELETE CASCADE,
  -- Optional per-exam-class-subject override of max_marks
  max_marks_override  NUMERIC(6,2)  DEFAULT NULL CHECK (max_marks_override IS NULL OR max_marks_override > 0),
  is_active           BOOLEAN       NOT NULL DEFAULT TRUE,
  created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),

  CONSTRAINT uq_ess_exam_class_subject UNIQUE (exam_id, class_id, subject_id)
);

COMMENT ON TABLE public.exam_subject_scope IS
  'Auto-populated from class_subjects when an exam is created for a set of classes.
   Defines exactly which subjects need marks entry per exam+class.
   academic_year_id denormalized for efficient year-scoped queries and RLS.';

-- ============================================================
-- SECTION 5: ALTER marks TABLE
-- ============================================================

-- 5.1: Add component_id column (nullable — NULL = simple legacy mark)
ALTER TABLE public.marks
  ADD COLUMN IF NOT EXISTS component_id INTEGER DEFAULT NULL
    REFERENCES public.subject_exam_components(id) ON DELETE SET NULL;

COMMENT ON COLUMN public.marks.component_id IS
  'Links this mark to a specific component (Theory/Practical/etc).
   NULL = simple total mark with no component breakdown (backward compatible with all existing data).
   When set: multiple rows per (student,exam,subject) with different component_ids are valid.';

-- 5.2: Drop the old unique INDEX on marks
-- From live DB inspection: enforced as INDEX named "unique_student_exam_subject"
-- NOT as a named constraint — so we must DROP INDEX, not DROP CONSTRAINT.
DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM pg_indexes
    WHERE schemaname = 'public'
      AND tablename  = 'marks'
      AND indexname  = 'unique_student_exam_subject'
  ) THEN
    DROP INDEX public.unique_student_exam_subject;
    RAISE NOTICE 'Dropped old marks unique index: unique_student_exam_subject';
  ELSE
    RAISE NOTICE 'Old marks unique index not found — already dropped or never existed. Skipping.';
  END IF;
END $$;

-- Also defensively drop any constraint-based version that might exist in some environments
DO $$
DECLARE
  v_con_name TEXT;
  v_marks_oid OID;
  v_attnum_student   SMALLINT;
  v_attnum_exam      SMALLINT;
  v_attnum_subject   SMALLINT;
  v_attnum_component SMALLINT;
BEGIN
  SELECT c.oid INTO v_marks_oid
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
  WHERE n.nspname = 'public' AND c.relname = 'marks';

  IF v_marks_oid IS NULL THEN RETURN; END IF;

  SELECT attnum INTO v_attnum_student   FROM pg_attribute WHERE attrelid = v_marks_oid AND attname = 'student_id'   AND NOT attisdropped;
  SELECT attnum INTO v_attnum_exam      FROM pg_attribute WHERE attrelid = v_marks_oid AND attname = 'exam_id'      AND NOT attisdropped;
  SELECT attnum INTO v_attnum_subject   FROM pg_attribute WHERE attrelid = v_marks_oid AND attname = 'subject_id'   AND NOT attisdropped;
  SELECT attnum INTO v_attnum_component FROM pg_attribute WHERE attrelid = v_marks_oid AND attname = 'component_id' AND NOT attisdropped;

  -- Find any UNIQUE constraint (not index) covering exactly {student_id, exam_id, subject_id} without component_id
  FOR v_con_name IN
    SELECT c.conname
    FROM pg_constraint c
    WHERE c.conrelid = v_marks_oid
      AND c.contype  = 'u'
      AND array_length(c.conkey, 1) = 3
      AND v_attnum_student = ANY(c.conkey)
      AND v_attnum_exam    = ANY(c.conkey)
      AND v_attnum_subject = ANY(c.conkey)
      AND (v_attnum_component IS NULL OR NOT (v_attnum_component = ANY(c.conkey)))
  LOOP
    RAISE NOTICE 'Dropping old marks unique constraint: %', v_con_name;
    EXECUTE format('ALTER TABLE public.marks DROP CONSTRAINT IF EXISTS %I', v_con_name);
  END LOOP;
END $$;

-- 5.3: Add new unique INDEX covering 4 columns including component_id
-- Using a UNIQUE INDEX (not constraint) to match existing pattern in this DB.
-- NULL semantics in PG unique indexes: two rows with the same (student, exam, subject)
-- but component_id = NULL are considered DISTINCT → existing rows safe.
-- Rows with identical (student, exam, subject, component_id) where component_id IS NOT NULL → enforced unique.
-- This creates the correct behavior: one simple mark per (student,exam,subject) when no components,
-- and one mark per component when components exist.
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_indexes
    WHERE schemaname = 'public'
      AND tablename  = 'marks'
      AND indexname  = 'uq_marks_student_exam_subject_component'
  ) THEN
    CREATE UNIQUE INDEX uq_marks_student_exam_subject_component
      ON public.marks (student_id, exam_id, subject_id, component_id);
    RAISE NOTICE 'Created new marks unique index: uq_marks_student_exam_subject_component';
  ELSE
    RAISE NOTICE 'marks unique index uq_marks_student_exam_subject_component already exists — skipping.';
  END IF;
END $$;

-- ============================================================
-- SECTION 6: ENHANCE exam_types
-- ============================================================

ALTER TABLE public.exam_types
  ADD COLUMN IF NOT EXISTS term_number     SMALLINT DEFAULT NULL
    CHECK (term_number IS NULL OR term_number IN (1, 2)),
  ADD COLUMN IF NOT EXISTS sequence_order  SMALLINT DEFAULT NULL
    CHECK (sequence_order IS NULL OR (sequence_order BETWEEN 1 AND 20));

-- assessment_category must be added in its own DO block (enum column)
DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public' AND table_name = 'exam_types' AND column_name = 'assessment_category'
  ) THEN
    ALTER TABLE public.exam_types
      ADD COLUMN assessment_category public.assessment_category_type NOT NULL DEFAULT 'formative';
    RAISE NOTICE 'Added exam_types.assessment_category';
  ELSE
    RAISE NOTICE 'exam_types.assessment_category already exists — skipping.';
  END IF;
END $$;

-- ============================================================
-- SECTION 7: ENHANCE report_card_templates
-- All nullable — zero impact on existing rows
-- ============================================================

ALTER TABLE public.report_card_templates
  ADD COLUMN IF NOT EXISTS exam_type_id               BIGINT      DEFAULT NULL
    REFERENCES public.exam_types(exam_type_id) ON DELETE SET NULL,
  ADD COLUMN IF NOT EXISTS grade_level_min             SMALLINT    DEFAULT NULL
    CHECK (grade_level_min IS NULL OR (grade_level_min >= -2 AND grade_level_min <= 12)),
  ADD COLUMN IF NOT EXISTS grade_level_max             SMALLINT    DEFAULT NULL
    CHECK (grade_level_max IS NULL OR (grade_level_max >= -2 AND grade_level_max <= 12)),
  -- Full layout schema: sections order, column definitions, display rules
  ADD COLUMN IF NOT EXISTS template_schema             JSONB       DEFAULT NULL,
  -- Per-component visibility: {"theory": true, "practical": false}
  ADD COLUMN IF NOT EXISTS component_visibility_rules  JSONB       DEFAULT NULL,
  -- How marks/grades are displayed
  ADD COLUMN IF NOT EXISTS grading_display_type        VARCHAR(10) DEFAULT NULL
    CHECK (grading_display_type IS NULL OR grading_display_type IN ('marks', 'grades', 'both')),
  ADD COLUMN IF NOT EXISTS include_attendance          BOOLEAN     DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS include_remarks             BOOLEAN     DEFAULT TRUE,
  ADD COLUMN IF NOT EXISTS include_co_scholastic       BOOLEAN     DEFAULT TRUE;

-- ============================================================
-- SECTION 8: TRIGGERS (updated_at) on new tables
-- update_updated_at_column() confirmed to exist in production
-- ============================================================

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_trigger
    WHERE tgname    = 'trg_sec_updated_at'
      AND tgrelid   = 'public.subject_exam_components'::regclass
  ) THEN
    CREATE TRIGGER trg_sec_updated_at
      BEFORE UPDATE ON public.subject_exam_components
      FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();
    RAISE NOTICE 'Created trigger trg_sec_updated_at on subject_exam_components';
  END IF;
END $$;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_trigger
    WHERE tgname    = 'trg_cac_updated_at'
      AND tgrelid   = 'public.class_assessment_config'::regclass
  ) THEN
    CREATE TRIGGER trg_cac_updated_at
      BEFORE UPDATE ON public.class_assessment_config
      FOR EACH ROW EXECUTE FUNCTION public.update_updated_at_column();
    RAISE NOTICE 'Created trigger trg_cac_updated_at on class_assessment_config';
  END IF;
END $$;

-- exam_subject_scope has no updated_at column — no trigger needed

-- ============================================================
-- SECTION 9: RLS
-- Pattern from live DB: school_id isolation via current_setting('app.current_school_id')
-- All three new tables have school_id directly on the row → audit_trigger compatible
-- ============================================================

-- subject_exam_components
ALTER TABLE public.subject_exam_components ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE tablename = 'subject_exam_components' AND policyname = 'rls_sec_school_isolation'
  ) THEN
    CREATE POLICY rls_sec_school_isolation ON public.subject_exam_components
      FOR ALL
      USING (
        school_id = (current_setting('app.current_school_id', TRUE))::INTEGER
        OR public.has_school_access(school_id)
      );
    RAISE NOTICE 'Created RLS policy on subject_exam_components';
  END IF;
END $$;

-- class_assessment_config
ALTER TABLE public.class_assessment_config ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE tablename = 'class_assessment_config' AND policyname = 'rls_cac_school_isolation'
  ) THEN
    CREATE POLICY rls_cac_school_isolation ON public.class_assessment_config
      FOR ALL
      USING (
        school_id = (current_setting('app.current_school_id', TRUE))::INTEGER
        OR public.has_school_access(school_id)
      );
    RAISE NOTICE 'Created RLS policy on class_assessment_config';
  END IF;
END $$;

-- exam_subject_scope
ALTER TABLE public.exam_subject_scope ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE tablename = 'exam_subject_scope' AND policyname = 'rls_ess_school_isolation'
  ) THEN
    CREATE POLICY rls_ess_school_isolation ON public.exam_subject_scope
      FOR ALL
      USING (
        school_id = (current_setting('app.current_school_id', TRUE))::INTEGER
        OR public.has_school_access(school_id)
      );
    RAISE NOTICE 'Created RLS policy on exam_subject_scope';
  END IF;
END $$;

-- ============================================================
-- SECTION 10: INDEXES
-- ============================================================

-- subject_exam_components
CREATE INDEX IF NOT EXISTS idx_sec_school_subject
  ON public.subject_exam_components (school_id, subject_id);

CREATE INDEX IF NOT EXISTS idx_sec_exam_type
  ON public.subject_exam_components (exam_type_id)
  WHERE exam_type_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_sec_grade_range
  ON public.subject_exam_components (school_id, grade_level_min, grade_level_max);

CREATE INDEX IF NOT EXISTS idx_sec_subject_et
  ON public.subject_exam_components (subject_id, exam_type_id);

-- class_assessment_config
CREATE INDEX IF NOT EXISTS idx_cac_school_year
  ON public.class_assessment_config (school_id, academic_year_id);

CREATE INDEX IF NOT EXISTS idx_cac_class
  ON public.class_assessment_config (class_id)
  WHERE class_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_cac_exam_type
  ON public.class_assessment_config (exam_type_id)
  WHERE exam_type_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_cac_grade_range
  ON public.class_assessment_config (school_id, grade_level_min, grade_level_max);

-- Priority-based lookup index: school+year+priority DESC = find most specific config fast
CREATE INDEX IF NOT EXISTS idx_cac_priority_lookup
  ON public.class_assessment_config (school_id, academic_year_id, priority DESC);

-- exam_subject_scope
CREATE INDEX IF NOT EXISTS idx_ess_exam_class
  ON public.exam_subject_scope (exam_id, class_id);

CREATE INDEX IF NOT EXISTS idx_ess_school_year
  ON public.exam_subject_scope (school_id, academic_year_id);

CREATE INDEX IF NOT EXISTS idx_ess_subject
  ON public.exam_subject_scope (subject_id);

-- marks: additional composite index for report card queries
CREATE INDEX IF NOT EXISTS idx_marks_student_subject_exam
  ON public.marks (student_id, subject_id, exam_id);

CREATE INDEX IF NOT EXISTS idx_marks_component
  ON public.marks (component_id)
  WHERE component_id IS NOT NULL;

-- exam_types new columns
CREATE INDEX IF NOT EXISTS idx_et_sequence
  ON public.exam_types (school_id, sequence_order)
  WHERE sequence_order IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_et_term
  ON public.exam_types (school_id, term_number)
  WHERE term_number IS NOT NULL;

-- report_card_templates
CREATE INDEX IF NOT EXISTS idx_rct_school
  ON public.report_card_templates (school_id);

CREATE INDEX IF NOT EXISTS idx_rct_exam_type
  ON public.report_card_templates (exam_type_id)
  WHERE exam_type_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_rct_grade_range
  ON public.report_card_templates (school_id, grade_level_min, grade_level_max)
  WHERE grade_level_min IS NOT NULL AND grade_level_max IS NOT NULL;

-- ============================================================
-- SECTION 11: VERIFICATION
-- ============================================================

DO $$
DECLARE
  -- enums
  v_e_comp     BOOLEAN; v_e_agg    BOOLEAN; v_e_grade  BOOLEAN;
  v_e_cat      BOOLEAN; v_e_skill  BOOLEAN;
  -- tables
  v_t_sec      BOOLEAN; v_t_cac    BOOLEAN; v_t_ess    BOOLEAN;
  -- columns: marks
  v_c_comp     BOOLEAN;
  -- columns: exam_types
  v_c_et_term  BOOLEAN; v_c_et_seq BOOLEAN; v_c_et_cat BOOLEAN;
  -- columns: report_card_templates
  v_c_rct_et   BOOLEAN; v_c_rct_schema BOOLEAN; v_c_rct_grading BOOLEAN;
  -- columns: class_assessment_config
  v_c_cac_pri  BOOLEAN; v_c_cac_act BOOLEAN;
  -- marks indexes
  v_i_old      BOOLEAN; -- should be FALSE (gone)
  v_i_new      BOOLEAN; -- should be TRUE
  v_i_3col     BOOLEAN; -- should be FALSE (gone)
  -- RLS
  v_rls_sec    BOOLEAN; v_rls_cac  BOOLEAN; v_rls_ess  BOOLEAN;
  -- triggers
  v_trg_sec    BOOLEAN; v_trg_cac  BOOLEAN;
BEGIN
  SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname='component_type_enum'      AND typnamespace='public'::regnamespace) INTO v_e_comp;
  SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname='aggregation_strategy_enum' AND typnamespace='public'::regnamespace) INTO v_e_agg;
  SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname='grading_mode_enum'         AND typnamespace='public'::regnamespace) INTO v_e_grade;
  SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname='assessment_category_type'  AND typnamespace='public'::regnamespace) INTO v_e_cat;
  SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname='skill_rating_type'         AND typnamespace='public'::regnamespace) INTO v_e_skill;

  SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='subject_exam_components') INTO v_t_sec;
  SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='class_assessment_config')  INTO v_t_cac;
  SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='exam_subject_scope')       INTO v_t_ess;

  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='marks'                   AND column_name='component_id')      INTO v_c_comp;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='exam_types'              AND column_name='term_number')        INTO v_c_et_term;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='exam_types'              AND column_name='sequence_order')      INTO v_c_et_seq;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='exam_types'              AND column_name='assessment_category') INTO v_c_et_cat;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='report_card_templates'   AND column_name='exam_type_id')        INTO v_c_rct_et;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='report_card_templates'   AND column_name='template_schema')     INTO v_c_rct_schema;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='report_card_templates'   AND column_name='grading_display_type') INTO v_c_rct_grading;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='class_assessment_config' AND column_name='priority')            INTO v_c_cac_pri;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='class_assessment_config' AND column_name='is_active')           INTO v_c_cac_act;

  -- marks indexes
  SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND tablename='marks' AND indexname='unique_student_exam_subject')              INTO v_i_old;
  SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND tablename='marks' AND indexname='uq_marks_student_exam_subject_component')  INTO v_i_new;
  -- any surviving 3-col constraint
  SELECT EXISTS (
    SELECT 1 FROM pg_constraint c
    JOIN pg_class t ON t.oid=c.conrelid JOIN pg_namespace n ON n.oid=t.relnamespace
    JOIN pg_attribute a1 ON a1.attrelid=t.oid AND a1.attname='student_id' AND a1.attnum=ANY(c.conkey)
    JOIN pg_attribute a2 ON a2.attrelid=t.oid AND a2.attname='exam_id'    AND a2.attnum=ANY(c.conkey)
    JOIN pg_attribute a3 ON a3.attrelid=t.oid AND a3.attname='subject_id' AND a3.attnum=ANY(c.conkey)
    WHERE n.nspname='public' AND t.relname='marks' AND c.contype='u' AND array_length(c.conkey,1)=3
  ) INTO v_i_3col;

  SELECT EXISTS (SELECT 1 FROM pg_policies WHERE tablename='subject_exam_components' AND policyname='rls_sec_school_isolation') INTO v_rls_sec;
  SELECT EXISTS (SELECT 1 FROM pg_policies WHERE tablename='class_assessment_config' AND policyname='rls_cac_school_isolation') INTO v_rls_cac;
  SELECT EXISTS (SELECT 1 FROM pg_policies WHERE tablename='exam_subject_scope'      AND policyname='rls_ess_school_isolation') INTO v_rls_ess;

  SELECT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname='trg_sec_updated_at' AND tgrelid='public.subject_exam_components'::regclass) INTO v_trg_sec;
  SELECT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname='trg_cac_updated_at' AND tgrelid='public.class_assessment_config'::regclass) INTO v_trg_cac;

  RAISE NOTICE '===== VERIFY: 20260412000002_academic_engine_phase0_final.sql =====';
  RAISE NOTICE '';
  RAISE NOTICE '--- ENUMS ---';
  RAISE NOTICE 'component_type_enum          : % (expected true)',  v_e_comp;
  RAISE NOTICE 'aggregation_strategy_enum    : % (expected true)',  v_e_agg;
  RAISE NOTICE 'grading_mode_enum            : % (expected true)',  v_e_grade;
  RAISE NOTICE 'assessment_category_type     : % (expected true)',  v_e_cat;
  RAISE NOTICE 'skill_rating_type            : % (expected true)',  v_e_skill;
  RAISE NOTICE '';
  RAISE NOTICE '--- TABLES ---';
  RAISE NOTICE 'subject_exam_components      : % (expected true)',  v_t_sec;
  RAISE NOTICE 'class_assessment_config      : % (expected true)',  v_t_cac;
  RAISE NOTICE 'exam_subject_scope           : % (expected true)',  v_t_ess;
  RAISE NOTICE '';
  RAISE NOTICE '--- COLUMNS ---';
  RAISE NOTICE 'marks.component_id           : % (expected true)',  v_c_comp;
  RAISE NOTICE 'exam_types.term_number        : % (expected true)',  v_c_et_term;
  RAISE NOTICE 'exam_types.sequence_order     : % (expected true)',  v_c_et_seq;
  RAISE NOTICE 'exam_types.assessment_category: % (expected true)',  v_c_et_cat;
  RAISE NOTICE 'rct.exam_type_id             : % (expected true)',  v_c_rct_et;
  RAISE NOTICE 'rct.template_schema          : % (expected true)',  v_c_rct_schema;
  RAISE NOTICE 'rct.grading_display_type     : % (expected true)',  v_c_rct_grading;
  RAISE NOTICE 'cac.priority                 : % (expected true)',  v_c_cac_pri;
  RAISE NOTICE 'cac.is_active                : % (expected true)',  v_c_cac_act;
  RAISE NOTICE '';
  RAISE NOTICE '--- MARKS UNIQUE INDEX MIGRATION ---';
  RAISE NOTICE 'Old index (unique_student_exam_subject) gone   : % (expected false)', v_i_old;
  RAISE NOTICE 'New index (4-col with component_id) exists     : % (expected true)',  v_i_new;
  RAISE NOTICE 'Old 3-col unique constraint (any name) gone    : % (expected false)', v_i_3col;
  RAISE NOTICE '';
  RAISE NOTICE '--- RLS ---';
  RAISE NOTICE 'subject_exam_components RLS  : % (expected true)',  v_rls_sec;
  RAISE NOTICE 'class_assessment_config RLS  : % (expected true)',  v_rls_cac;
  RAISE NOTICE 'exam_subject_scope RLS       : % (expected true)',  v_rls_ess;
  RAISE NOTICE '';
  RAISE NOTICE '--- TRIGGERS ---';
  RAISE NOTICE 'subject_exam_components updated_at: % (expected true)', v_trg_sec;
  RAISE NOTICE 'class_assessment_config updated_at: % (expected true)', v_trg_cac;
  RAISE NOTICE '';
  RAISE NOTICE '===================================================';
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;