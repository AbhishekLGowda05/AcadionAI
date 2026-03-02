-- Fix grade_point precision from default NUMERIC to NUMERIC(4,2).
-- ALTER COLUMN TYPE is idempotent (no-op if type already matches).

BEGIN;

ALTER TABLE grade_definitions
ALTER COLUMN grade_point TYPE NUMERIC(4,2);

-- VERIFICATION
DO $$
DECLARE
  v_type TEXT;
BEGIN
  SELECT data_type || '(' || numeric_precision || ',' || numeric_scale || ')'
  INTO v_type
  FROM information_schema.columns
  WHERE table_schema = 'public' AND table_name = 'grade_definitions' AND column_name = 'grade_point';

  RAISE NOTICE '===== VERIFY: 20260218100509_fix_grade_point_precision.sql =====';
  RAISE NOTICE 'grade_definitions.grade_point type: % (expected numeric(4,2))', v_type;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;
