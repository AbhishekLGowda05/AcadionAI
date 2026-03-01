-- =============================================================================
-- Migration: 20260226000000_auto_assign_role_on_profile_create.sql
-- Purpose: Automatically populate user_roles when a profile is created.
--
-- TRIGGER CHAIN (complete flow after user creation):
--   1. auth.users INSERT (new user created via Admin API)
--   2. → handle_new_user() fires (auth schema trigger)
--         → creates public.profiles row with school_id from app_metadata
--   3. → assign_role_on_profile_create() fires (public schema trigger) ← NEW
--         → reads role name from auth.users.raw_app_meta_data
--         → looks up role_id in public.roles_definition
--         → inserts row into public.user_roles
--   4. → create_user_preferences_trigger fires (already exists)
--         → creates user_preferences row
--
-- RESULT: Every new user automatically gets profiles + user_roles +
--   user_preferences populated in a single atomic chain.
--
-- ROLES SUPPORTED: admin, teacher, student, parent, super_admin,
--   accountant, front_office, librarian (anything in roles_definition)
--   Any unrecognised role name → silently skipped, logged to server logs.
-- =============================================================================

BEGIN;

CREATE OR REPLACE FUNCTION public.assign_role_on_profile_create()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth
AS $$
DECLARE
  v_role_name TEXT;
  v_role_id   INTEGER;
  v_assigned_by UUID;
BEGIN
  -- Read the role name that was set in app_metadata when the user was
  -- created via the Admin API. This is the raw string e.g. "admin".
  SELECT raw_app_meta_data->>'role'
  INTO   v_role_name
  FROM   auth.users
  WHERE  id = NEW.user_id;

  -- If no role is set in app_metadata, log and exit cleanly.
  -- Do NOT raise an exception — a missing role should not block
  -- the entire user creation chain.
  IF v_role_name IS NULL OR v_role_name = '' THEN
    RAISE LOG 'assign_role_on_profile_create: no role in app_metadata for user %', NEW.user_id;
    RETURN NEW;
  END IF;

  -- Look up the role_id from roles_definition.
  -- LOWER() makes it case-insensitive: "Admin" and "admin" both work.
  SELECT role_id
  INTO   v_role_id
  FROM   public.roles_definition
  WHERE  LOWER(role_name) = LOWER(v_role_name)
  LIMIT  1;

  -- If role name doesn't match any row in roles_definition, log and exit.
  -- This protects against typos in app_metadata (e.g. "admim" instead of "admin").
  IF v_role_id IS NULL THEN
    RAISE LOG 'assign_role_on_profile_create: role "%" not found in roles_definition for user %',
      v_role_name, NEW.user_id;
    RETURN NEW;
  END IF;

  -- Use the user themselves as assigned_by for system-created role assignments.
  -- This is correct — the system created this on their behalf at signup.
  v_assigned_by := NEW.user_id;

  -- Insert the role assignment.
  -- ON CONFLICT DO NOTHING makes this idempotent — safe if trigger fires
  -- multiple times or if a role was already manually assigned.
  INSERT INTO public.user_roles (
    user_id,
    role_id,
    assigned_at,
    assigned_by
  )
  VALUES (
    NEW.user_id,
    v_role_id,
    NOW(),
    v_assigned_by
  )
  ON CONFLICT DO NOTHING;

  RAISE LOG 'assign_role_on_profile_create: assigned role "%" (id=%) to user %',
    v_role_name, v_role_id, NEW.user_id;

  RETURN NEW;

EXCEPTION WHEN OTHERS THEN
  -- Log but never block the profile insert.
  -- A failed role assignment is recoverable. A blocked signup is not.
  RAISE LOG 'assign_role_on_profile_create: ERROR for user %: %', NEW.user_id, SQLERRM;
  RETURN NEW;
END;
$$;

-- Attach the trigger to public.profiles.
-- AFTER INSERT ensures the profile row is fully committed before we
-- try to insert into user_roles (which FK references profiles.user_id).
DROP TRIGGER IF EXISTS assign_role_after_profile_create ON public.profiles;

CREATE TRIGGER assign_role_after_profile_create
  AFTER INSERT ON public.profiles
  FOR EACH ROW
  EXECUTE FUNCTION public.assign_role_on_profile_create();

-- Verification
DO $$
DECLARE
  v_trigger_exists boolean;
  v_function_exists boolean;
BEGIN
  SELECT EXISTS (
    SELECT 1 FROM pg_trigger WHERE tgname = 'assign_role_after_profile_create'
  ) INTO v_trigger_exists;

  SELECT EXISTS (
    SELECT 1 FROM pg_proc WHERE proname = 'assign_role_on_profile_create'
  ) INTO v_function_exists;

  RAISE NOTICE '===== MIGRATION VERIFICATION =====';
  RAISE NOTICE 'assign_role_on_profile_create fn : % (expected true)', v_function_exists;
  RAISE NOTICE 'assign_role_after_profile_create  : % (expected true)', v_trigger_exists;
  RAISE NOTICE '==================================';
  RAISE NOTICE 'Full auto-chain now active:';
  RAISE NOTICE '  auth.users INSERT';
  RAISE NOTICE '  → handle_new_user → profiles INSERT';
  RAISE NOTICE '  → assign_role_after_profile_create → user_roles INSERT';
  RAISE NOTICE '  → create_user_preferences_trigger → user_preferences INSERT';
END $$;

COMMIT;
