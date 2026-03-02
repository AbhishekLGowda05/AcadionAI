-- Add unique constraint per grade per scale.
-- Idempotent: safe to replay.

BEGIN;

ALTER TABLE grade_definitions DROP CONSTRAINT IF EXISTS unique_grade_per_scale;
ALTER TABLE grade_definitions
ADD CONSTRAINT unique_grade_per_scale
UNIQUE (school_id, scale_id, grade_name);

-- VERIFICATION
DO $$
DECLARE
  v_con BOOLEAN;
BEGIN
  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'unique_grade_per_scale') INTO v_con;

  RAISE NOTICE '===== VERIFY: 20260220054341_add_constraint_to_grade_definitions.sql =====';
  RAISE NOTICE 'unique_grade_per_scale exists: % (expected true)', v_con;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;