-- Add language_level column and check constraint to subjects table.
-- Idempotent: safe to replay.

BEGIN;

ALTER TABLE public.subjects
ADD COLUMN IF NOT EXISTS language_level integer;

COMMENT ON COLUMN public.subjects.language_level
IS '1 = first language, 2 = second, 3 = third; NULL for non-language subjects';

ALTER TABLE public.subjects DROP CONSTRAINT IF EXISTS ck_subjects_language_level;
ALTER TABLE public.subjects
ADD CONSTRAINT ck_subjects_language_level
CHECK (language_level IN (1, 2, 3));

-- VERIFICATION
DO $$
DECLARE
  v_col_exists BOOLEAN;
  v_con_exists BOOLEAN;
BEGIN
  SELECT EXISTS (
    SELECT 1 FROM information_schema.columns
    WHERE table_schema = 'public' AND table_name = 'subjects' AND column_name = 'language_level'
  ) INTO v_col_exists;

  SELECT EXISTS (
    SELECT 1 FROM pg_constraint WHERE conname = 'ck_subjects_language_level'
  ) INTO v_con_exists;

  RAISE NOTICE '===== VERIFY: 20260210093404_add_language_level_to_subjects.sql =====';
  RAISE NOTICE 'subjects.language_level exists    : % (expected true)', v_col_exists;
  RAISE NOTICE 'ck_subjects_language_level exists  : % (expected true)', v_con_exists;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;
