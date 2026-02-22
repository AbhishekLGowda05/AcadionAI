-- ================================================================
-- Migration: Role Model Alignment
-- Date: 2026-02-22
-- Author: AcadionAI Backend Engineering
-- Purpose: Align database to confirmed binary role model.
--   1. Add created_by to schools for super_admin ownership
--   2. Drop admin_school_access table (binary model = no cross-school)
--   3. Stamp existing schools with created_by
--   4. Add helpful views for super_admin queries
--   5. Update RLS policies for new ownership pattern
-- ================================================================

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
-- STEP 2: Stamp existing test schools with superadmin owner
-- Replace the UUID below with your actual superadmin UUID
-- ────────────────────────────────────────────────────────────────


-- Verify:
-- SELECT school_id, name, created_by FROM public.schools;

-- ────────────────────────────────────────────────────────────────
-- STEP 3: Drop admin_school_access table (no longer needed)
-- Binary role model: you are either super_admin or admin of ONE school
-- ────────────────────────────────────────────────────────────────
DROP TABLE IF EXISTS public.admin_school_access CASCADE;

-- ────────────────────────────────────────────────────────────────
-- STEP 4: Update RLS on schools table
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
-- STEP 5: DB trigger to auto-stamp created_by on INSERT
-- This ensures every school created via API has created_by set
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

-- ────────────────────────────────────────────────────────────────
-- STEP 6: Set AI quota for Springfield Academy (school_id=2)
-- This is how quotas are managed — directly via SQL, not API
-- ────────────────────────────────────────────────────────────────


-- ────────────────────────────────────────────────────────────────
-- STEP 7: Final verification queries
-- ────────────────────────────────────────────────────────────────
SELECT
  s.school_id,
  s.name,
  s.created_by,
  u.email AS owner_email
FROM public.schools s
LEFT JOIN auth.users u ON u.id = s.created_by
ORDER BY s.school_id;

SELECT * FROM public.school_ai_quotas WHERE school_id = 2;

-- ================================================================
-- END OF MIGRATION
-- ================================================================
