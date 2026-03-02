-- Make code NOT NULL and add unique constraint per school.
-- Idempotent: safe to replay.

BEGIN;

-- SET NOT NULL is idempotent (no-op if already NOT NULL)
ALTER TABLE exam_types
ALTER COLUMN code SET NOT NULL;

-- Constraint: DROP + ADD pattern for replay safety
ALTER TABLE exam_types DROP CONSTRAINT IF EXISTS exam_types_school_code_unique;
ALTER TABLE exam_types
ADD CONSTRAINT exam_types_school_code_unique
UNIQUE (school_id, code);

-- VERIFICATION
DO $$
DECLARE
  v_not_null BOOLEAN;
  v_con_exists BOOLEAN;
BEGIN
  SELECT is_nullable = 'NO' INTO v_not_null
  FROM information_schema.columns
  WHERE table_schema='public' AND table_name='exam_types' AND column_name='code';

  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'exam_types_school_code_unique') INTO v_con_exists;

  RAISE NOTICE '===== VERIFY: 20260220045337_fix_exam_type_code_constraint.sql =====';
  RAISE NOTICE 'exam_types.code NOT NULL            : % (expected true)', v_not_null;
  RAISE NOTICE 'exam_types_school_code_unique exists : % (expected true)', v_con_exists;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;