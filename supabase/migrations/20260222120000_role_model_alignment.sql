-- ================================================================
-- Migration: Role Model Alignment
-- Date: 2026-02-22
-- Author: AcadionAI Backend Engineering
-- Purpose: Align database to confirmed binary role model.
--   1. Add created_by to schools for super_admin ownership
--   2. Drop admin_school_access table (binary model = no cross-school)
--   3. Update RLS policies for new ownership pattern
--   4. DB trigger to auto-stamp created_by on INSERT
-- ================================================================

BEGIN;

-- ────────────────────────────────────────────────────────────────
-- STEP 1: Add ownership column to schools
-- ────────────────────────────────────────────────────────────────
ALTER TABLE public.schools
  ADD COLUMN IF NOT EXISTS created_by UUID
  REFERENCES auth.users(id) ON DELETE SET NULL;

COMMENT ON COLUMN public.schools.created_by IS
  'UUID of the super_admin who created this school. NULL = platform-seeded.';

CREATE INDEX IF NOT EXISTS idx_schools_created_by
  ON public.schools(created_by)
  WHERE created_by IS NOT NULL;

-- ────────────────────────────────────────────────────────────────
-- STEP 2: Drop admin_school_access table (no longer needed)
-- Binary role model: you are either super_admin or admin of ONE school
-- ────────────────────────────────────────────────────────────────
DROP TABLE IF EXISTS public.admin_school_access CASCADE;

-- ────────────────────────────────────────────────────────────────
-- STEP 3: Update RLS on schools table
-- super_admin sees only their own schools (created_by = auth.uid())
-- admin sees only their own school (matches profiles.school_id)
-- ────────────────────────────────────────────────────────────────

-- Drop old policies that relied on admin_school_access
DROP POLICY IF EXISTS unified_schools_SELECT ON public.schools;
DROP POLICY IF EXISTS unified_schools_INSERT ON public.schools;
DROP POLICY IF EXISTS unified_schools_UPDATE ON public.schools;
DROP POLICY IF EXISTS unified_schools_DELETE ON public.schools;

-- Drop new-style policies if they already exist (idempotent replay)
DROP POLICY IF EXISTS schools_select ON public.schools;
DROP POLICY IF EXISTS schools_insert ON public.schools;
DROP POLICY IF EXISTS schools_update ON public.schools;
DROP POLICY IF EXISTS schools_delete ON public.schools;

-- New SELECT policy
CREATE POLICY schools_select ON public.schools
  FOR SELECT USING (
    -- super_admin sees their own schools
    (created_by = auth.uid())
    OR
    -- admin/teacher/student see their own school
    (school_id IN (
      SELECT school_id FROM public.profiles
      WHERE user_id = auth.uid()
    ))
  );

-- New INSERT policy (super_admin only, created_by auto-stamped by trigger)
CREATE POLICY schools_insert ON public.schools
  FOR INSERT WITH CHECK (
    EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
    )
  );

-- New UPDATE policy
CREATE POLICY schools_update ON public.schools
  FOR UPDATE USING (
    -- super_admin updates their own schools
    (created_by = auth.uid())
    OR
    -- admin updates their own school
    (school_id IN (
      SELECT school_id FROM public.profiles
      WHERE user_id = auth.uid()
    ) AND EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'admin'
    ))
  );

-- New DELETE policy (super_admin only, their schools)
CREATE POLICY schools_delete ON public.schools
  FOR DELETE USING (created_by = auth.uid());

-- ────────────────────────────────────────────────────────────────
-- STEP 4: DB trigger to auto-stamp created_by on INSERT
-- ────────────────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION public.stamp_school_created_by()
RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER AS $$
BEGIN
  IF NEW.created_by IS NULL THEN
    NEW.created_by := auth.uid();
  END IF;
  RETURN NEW;
END; $$;

DROP TRIGGER IF EXISTS trg_stamp_school_created_by ON public.schools;
CREATE TRIGGER trg_stamp_school_created_by
  BEFORE INSERT ON public.schools
  FOR EACH ROW EXECUTE FUNCTION public.stamp_school_created_by();

-- ================================================================
-- END OF MIGRATION
-- ================================================================

-- VERIFICATION
DO $$
DECLARE
  v_created_by_exists BOOLEAN;
  v_asa_dropped BOOLEAN;
  v_policy_count INTEGER;
  v_trigger_exists BOOLEAN;
BEGIN
  SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='schools' AND column_name='created_by') INTO v_created_by_exists;
  SELECT NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='admin_school_access') INTO v_asa_dropped;
  SELECT COUNT(*) INTO v_policy_count FROM pg_policies WHERE schemaname='public' AND tablename='schools';
  SELECT EXISTS (SELECT 1 FROM pg_trigger WHERE tgname = 'trg_stamp_school_created_by') INTO v_trigger_exists;

  RAISE NOTICE '===== VERIFY: 20260222120000_role_model_alignment.sql =====';
  RAISE NOTICE 'schools.created_by exists          : % (expected true)', v_created_by_exists;
  RAISE NOTICE 'admin_school_access dropped         : % (expected true)', v_asa_dropped;
  RAISE NOTICE 'schools RLS policies               : % (expected 4)', v_policy_count;
  RAISE NOTICE 'trg_stamp_school_created_by exists  : % (expected true)', v_trigger_exists;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;
