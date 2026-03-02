-- Add total_marks and passing_marks to exams table.
-- Idempotent: safe to replay.

BEGIN;

ALTER TABLE exams
ADD COLUMN IF NOT EXISTS total_marks NUMERIC(6,2),
ADD COLUMN IF NOT EXISTS passing_marks NUMERIC(6,2);

-- Constraint: DROP + ADD pattern for replay safety
ALTER TABLE exams DROP CONSTRAINT IF EXISTS exams_marks_check;
ALTER TABLE exams
ADD CONSTRAINT exams_marks_check
CHECK (
    passing_marks IS NULL
    OR total_marks IS NULL
    OR passing_marks <= total_marks
);

-- VERIFICATION
DO $$
DECLARE
  v_total BOOLEAN;
  v_passing BOOLEAN;
  v_con BOOLEAN;
BEGIN
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='exams' AND column_name='total_marks') INTO v_total;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='exams' AND column_name='passing_marks') INTO v_passing;
  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'exams_marks_check') INTO v_con;

  RAISE NOTICE '===== VERIFY: 20260220051430_add_marks_to_exams.sql =====';
  RAISE NOTICE 'exams.total_marks exists   : % (expected true)', v_total;
  RAISE NOTICE 'exams.passing_marks exists : % (expected true)', v_passing;
  RAISE NOTICE 'exams_marks_check exists   : % (expected true)', v_con;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;