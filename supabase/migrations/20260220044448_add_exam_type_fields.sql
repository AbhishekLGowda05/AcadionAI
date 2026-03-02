-- Add code, weightage, and is_active columns to exam_types.
-- Idempotent: safe to replay.

BEGIN;

ALTER TABLE exam_types
ADD COLUMN IF NOT EXISTS code VARCHAR(50),
ADD COLUMN IF NOT EXISTS weightage NUMERIC(5,2),
ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;

-- Constraint: DROP + ADD pattern for replay safety
ALTER TABLE exam_types DROP CONSTRAINT IF EXISTS exam_types_weightage_check;
ALTER TABLE exam_types
ADD CONSTRAINT exam_types_weightage_check
CHECK (weightage IS NULL OR (weightage >= 0 AND weightage <= 100));

-- Backfill existing rows
UPDATE exam_types
SET is_active = TRUE
WHERE is_active IS NULL;

-- VERIFICATION
DO $$
DECLARE
  v_code_exists BOOLEAN;
  v_weightage_exists BOOLEAN;
  v_is_active_exists BOOLEAN;
  v_con_exists BOOLEAN;
BEGIN
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='exam_types' AND column_name='code') INTO v_code_exists;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='exam_types' AND column_name='weightage') INTO v_weightage_exists;
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='exam_types' AND column_name='is_active') INTO v_is_active_exists;
  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'exam_types_weightage_check') INTO v_con_exists;

  RAISE NOTICE '===== VERIFY: 20260220044448_add_exam_type_fields.sql =====';
  RAISE NOTICE 'exam_types.code exists             : % (expected true)', v_code_exists;
  RAISE NOTICE 'exam_types.weightage exists         : % (expected true)', v_weightage_exists;
  RAISE NOTICE 'exam_types.is_active exists         : % (expected true)', v_is_active_exists;
  RAISE NOTICE 'exam_types_weightage_check exists   : % (expected true)', v_con_exists;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;