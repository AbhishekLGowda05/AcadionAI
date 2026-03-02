-- Add scale_id column and FK to grade_definitions.
-- Idempotent: safe to replay.

BEGIN;

ALTER TABLE grade_definitions
ADD COLUMN IF NOT EXISTS scale_id BIGINT;

-- FK constraint: DROP + ADD pattern for replay safety
ALTER TABLE grade_definitions DROP CONSTRAINT IF EXISTS grade_definitions_scale_id_fkey;
ALTER TABLE grade_definitions
ADD CONSTRAINT grade_definitions_scale_id_fkey
FOREIGN KEY (scale_id)
REFERENCES grading_scales(id)
ON DELETE CASCADE;

-- Performance index
CREATE INDEX IF NOT EXISTS idx_grade_definitions_scale_id
ON grade_definitions(scale_id);

-- VERIFICATION
DO $$
DECLARE
  v_col BOOLEAN;
  v_fk BOOLEAN;
  v_idx BOOLEAN;
BEGIN
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='grade_definitions' AND column_name='scale_id') INTO v_col;
  SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'grade_definitions_scale_id_fkey') INTO v_fk;
  SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND indexname='idx_grade_definitions_scale_id') INTO v_idx;

  RAISE NOTICE '===== VERIFY: 20260220053211_add_scale_id_to_grade_definitions.sql =====';
  RAISE NOTICE 'grade_definitions.scale_id exists       : % (expected true)', v_col;
  RAISE NOTICE 'grade_definitions_scale_id_fkey exists   : % (expected true)', v_fk;
  RAISE NOTICE 'idx_grade_definitions_scale_id exists    : % (expected true)', v_idx;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;