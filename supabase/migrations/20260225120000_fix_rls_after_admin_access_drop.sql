-- ================================================================
-- Migration: Fix RLS Policies After admin_school_access Drop
-- Date: 2026-02-25
-- Author: AcadionAI Backend Engineering
-- Purpose: Replace RLS policies on school_settings and profiles
--          that reference the dropped admin_school_access table.
--
--   Migration 20260222120000 dropped admin_school_access but only
--   updated schools RLS policies. The old unified_* policies on
--   school_settings and profiles still subquery admin_school_access
--   and will fail on preview branches (table does not exist).
--
--   This migration replaces them with binary-role-model policies:
--     super_admin → owns school via schools.created_by
--     admin       → manages own school via profiles.school_id
--
--   NOTE: Many other tables (inventory, library, payroll, etc.)
--   also have RLS policies referencing admin_school_access. Those
--   policies are currently not evaluated because the backend uses
--   service_role (which bypasses RLS). A follow-up migration should
--   update them if direct-client (anon/authenticated) access is
--   ever enabled for those tables.
-- ================================================================

BEGIN;

-- ────────────────────────────────────────────────────────────────
-- PART 1: SCHOOL_SETTINGS — Drop old policies, create new ones
-- ────────────────────────────────────────────────────────────────

DROP POLICY IF EXISTS "unified_school_settings_SELECT" ON public.school_settings;
DROP POLICY IF EXISTS "unified_school_settings_INSERT" ON public.school_settings;
DROP POLICY IF EXISTS "unified_school_settings_UPDATE" ON public.school_settings;
DROP POLICY IF EXISTS "unified_school_settings_DELETE" ON public.school_settings;

-- SELECT: admin/super_admin can read, any user in the same school can read
CREATE POLICY school_settings_select ON public.school_settings
  FOR SELECT USING (
    -- Any user can read settings for their own school
    (school_id IN (
      SELECT p.school_id FROM public.profiles p
      WHERE p.user_id = auth.uid()
    ))
    OR
    -- super_admin can read settings for schools they created
    (school_id IN (
      SELECT s.school_id FROM public.schools s
      WHERE s.created_by = auth.uid()
    ))
  );

-- INSERT: admin of same school, or super_admin who owns the school
CREATE POLICY school_settings_insert ON public.school_settings
  FOR INSERT WITH CHECK (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'admin'
        AND p.school_id = school_settings.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = school_settings.school_id
    ))
  );

-- UPDATE: admin of same school, or super_admin who owns the school
CREATE POLICY school_settings_update ON public.school_settings
  FOR UPDATE USING (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'admin'
        AND p.school_id = school_settings.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = school_settings.school_id
    ))
  );

-- DELETE: admin of same school, or super_admin who owns the school
CREATE POLICY school_settings_delete ON public.school_settings
  FOR DELETE USING (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'admin'
        AND p.school_id = school_settings.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = school_settings.school_id
    ))
  );


-- ────────────────────────────────────────────────────────────────
-- PART 2: PROFILES — Drop old policies, create new ones
-- ────────────────────────────────────────────────────────────────

DROP POLICY IF EXISTS "unified_profiles_SELECT" ON public.profiles;
DROP POLICY IF EXISTS "unified_profiles_INSERT" ON public.profiles;
DROP POLICY IF EXISTS "unified_profiles_UPDATE" ON public.profiles;
DROP POLICY IF EXISTS "unified_profiles_DELETE" ON public.profiles;

-- SELECT: own profile, same school (active), admin of same school,
--         super_admin who created the school
CREATE POLICY profiles_select ON public.profiles
  FOR SELECT USING (
    -- Own profile
    (user_id = auth.uid())
    OR
    -- Same school, active users only
    (school_id IN (
      SELECT p.school_id FROM public.profiles p
      WHERE p.user_id = auth.uid()
    ) AND is_active = true)
    OR
    -- super_admin can see profiles for schools they created
    (school_id IN (
      SELECT s.school_id FROM public.schools s
      WHERE s.created_by = auth.uid()
    ))
  );

-- INSERT: admin of same school, or super_admin who owns the school
CREATE POLICY profiles_insert ON public.profiles
  FOR INSERT WITH CHECK (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'admin'
        AND p.school_id = profiles.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = profiles.school_id
    ))
  );

-- UPDATE: admin of same school, or super_admin who owns the school
CREATE POLICY profiles_update ON public.profiles
  FOR UPDATE USING (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'admin'
        AND p.school_id = profiles.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = profiles.school_id
    ))
  );

-- DELETE: admin of same school, or super_admin who owns the school
CREATE POLICY profiles_delete ON public.profiles
  FOR DELETE USING (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'admin'
        AND p.school_id = profiles.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = profiles.school_id
    ))
  );


-- ────────────────────────────────────────────────────────────────
-- PART 3: Drop the view_own_access policy on admin_school_access
--         (table was already dropped, policy may linger)
-- ────────────────────────────────────────────────────────────────

-- This will silently do nothing if the table/policy is already gone.
DO $$
BEGIN
  EXECUTE 'DROP POLICY IF EXISTS "view_own_access" ON public.admin_school_access';
EXCEPTION WHEN undefined_table THEN
  NULL;
END $$;


-- ────────────────────────────────────────────────────────────────
-- VERIFICATION
-- ────────────────────────────────────────────────────────────────

DO $$
DECLARE
  v_ss_count integer;
  v_pr_count integer;
BEGIN
  SELECT COUNT(*) INTO v_ss_count
  FROM pg_policies
  WHERE schemaname = 'public' AND tablename = 'school_settings';

  SELECT COUNT(*) INTO v_pr_count
  FROM pg_policies
  WHERE schemaname = 'public' AND tablename = 'profiles';

  RAISE NOTICE '';
  RAISE NOTICE '===== RLS POLICY FIX VERIFICATION =====';
  RAISE NOTICE 'school_settings policies: % (expected 4)', v_ss_count;
  RAISE NOTICE 'profiles policies:        % (expected 4)', v_pr_count;
  RAISE NOTICE '========================================';
  RAISE NOTICE '';
END $$;

COMMIT;
