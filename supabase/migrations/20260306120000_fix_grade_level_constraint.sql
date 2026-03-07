-- ============================================================
-- Migration: Fix grade_level constraint on classes table
-- Created: 2026-03-06
-- Reason: Indian school taxonomy requires pre-primary grades
--         (Nursery, LKG, UKG) to have grade_level values of
--         -2, -1, 0 respectively. The old constraint (>= 1)
--         incorrectly collapsed these into Class 1/2/3 values.
--
-- Grade Level Mapping (Indian Schools):
--   -2 = Nursery / Playgroup / Pre-Nursery
--   -1 = LKG (Lower KG / Junior KG)
--    0 = UKG (Upper KG / Senior KG)
--    1 = Class 1 ... 12 = Class 12
--
-- HOW TO RUN:
--   1. Open Supabase Dashboard → SQL Editor
--   2. Select your PREVIEW database branch
--   3. Paste and run this file
--   4. Verify with: SELECT name, grade_level FROM public.classes ORDER BY grade_level;
--   5. Only push to production after ingestion test passes on preview
-- ============================================================

BEGIN;

-- Step 1: Drop the old constraint that blocks pre-primary grades
ALTER TABLE public.classes
DROP CONSTRAINT IF EXISTS classes_grade_level_check;

-- Step 2: Add the corrected constraint that supports pre-primary
ALTER TABLE public.classes
ADD CONSTRAINT classes_grade_level_check
CHECK (grade_level >= -2 AND grade_level <= 12);

-- Step 3: Add documentation comment on the column
COMMENT ON COLUMN public.classes.grade_level IS
'-2=Nursery/Playgroup, -1=LKG (Junior KG), 0=UKG (Senior KG), 1-12=Class 1 through Class 12. Indian school taxonomy.';

-- Step 4: Verification query — run this after applying to confirm
-- SELECT name, section, grade_level FROM public.classes ORDER BY grade_level, name, section;

COMMIT;
