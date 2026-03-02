-- =============================================================================
-- Migration: 20260301000000_fix_trigger_chain_race_condition.sql
-- Project:   AcadionAI
-- Date:      2026-03-01
-- Author:    AcadionAI Backend Engineering
-- Apply to:  ALL databases (preview + production main)
-- =============================================================================
--
-- PROBLEM BEING FIXED:
--   Two compounding failures in the user creation trigger chain:
--
--   FAILURE 1 — Supabase app_metadata race condition:
--     Supabase fires the auth.users INSERT trigger (on_auth_user_created)
--     BEFORE raw_app_meta_data is fully committed to the row. So
--     handle_new_user() reads school_id = NULL and assign_role_on_profile_create()
--     reads role = NULL from app_metadata. Both silently exit with RAISE LOG.
--     Result: profile created with school_id=NULL, no role assigned.
--
--   FAILURE 2 — Portal upsert is UPDATE, not INSERT:
--     The auth portal (Step 4) corrects school_id by calling
--     POST /rest/v1/profiles with Prefer: resolution=merge-duplicates.
--     On an existing row this executes as UPDATE, not INSERT.
--     assign_role_after_profile_create is AFTER INSERT only — it never
--     fires for updates. So even after school_id is corrected, the role
--     is never assigned.
--     Result: user_roles remains empty permanently.
--
-- THE FIX — Three-part solution:
--
--   FIX 1 — handle_new_user: Single read of app_metadata with COALESCE
--     fallback. If NULL, exit cleanly with RAISE LOG. The portal Step 4
--     UPDATE will correct school_id via the UPDATE trigger below.
--
--   FIX 2 — assign_role_on_profile_create: Also fires on UPDATE
--     (changed trigger to AFTER INSERT OR UPDATE). Adds idempotency
--     guard — only assigns role if user has no role yet. Single read
--     with COALESCE fallback — no retry loop.
--
--   FIX 3 — audit_profile_changes + audit_trigger: Consolidated here
--     for completeness. NULL guard and 3-strategy school_id resolution
--     ensure audit logging never blocks the profile pipeline.
--
-- EXISTING MIGRATIONS — DO NOT EDIT:
--   20260221160000_handle_new_user_trigger_and_jwt_hook.sql  → superseded by FIX 1
--   20260226000000_auto_assign_role_on_profile_create.sql    → superseded by FIX 2
--   (All other migrations untouched)
--
-- =============================================================================

BEGIN;

-- =============================================================================
-- FIX 1: handle_new_user() — Single read, no pg_sleep
--
-- Reads app_metadata once with COALESCE. If school_id or role is NULL,
-- logs and continues. The portal Step 4 UPDATE will correct the profile,
-- which fires the assign_role trigger (FIX 2) to complete the chain.
-- =============================================================================

CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth
AS $$
DECLARE
  v_school_id  INTEGER;
  v_role_name  TEXT;
  v_first_name TEXT;
  v_last_name  TEXT;
BEGIN
  v_first_name := COALESCE(NEW.raw_user_meta_data->>'first_name', '');
  v_last_name  := COALESCE(NEW.raw_user_meta_data->>'last_name', '');

  -- Single read of app_metadata — no retry loop.
  -- Supabase may not have committed app_metadata yet at this point.
  -- If NULL, the profile is created with school_id=NULL.
  -- The portal Step 4 UPDATE will correct it.
  v_school_id := (NEW.raw_app_meta_data->>'school_id')::INTEGER;
  v_role_name := COALESCE(NEW.raw_app_meta_data->>'role', '');

  IF v_role_name = '' THEN
    RAISE LOG 'handle_new_user: app_metadata role is NULL for user %. Profile will be created with school_id=%. Portal Step 4 will correct if needed.',
      NEW.id, v_school_id;
  END IF;

  -- Insert the profile row.
  -- ON CONFLICT DO NOTHING: if profile already exists, skip (idempotent).
  INSERT INTO public.profiles (
    user_id,
    school_id,
    first_name,
    last_name,
    is_active,
    created_at,
    updated_at
  )
  VALUES (
    NEW.id,
    v_school_id,
    v_first_name,
    v_last_name,
    true,
    NOW(),
    NOW()
  )
  ON CONFLICT (user_id) DO NOTHING;

  RETURN NEW;

EXCEPTION WHEN OTHERS THEN
  RAISE LOG 'handle_new_user: ERROR for user %: %', NEW.id, SQLERRM;
  RETURN NEW;
END;
$$;

-- Ensure the trigger exists (idempotent)
DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
  AFTER INSERT ON auth.users
  FOR EACH ROW
  EXECUTE FUNCTION public.handle_new_user();


-- =============================================================================
-- FIX 2: assign_role_on_profile_create() — Fire on INSERT OR UPDATE, no pg_sleep
--
-- Single read of app_metadata with COALESCE fallback.
-- If role is still NULL, exit cleanly — the portal Step 4 UPDATE will
-- fire this trigger again when it corrects the profile.
-- =============================================================================

CREATE OR REPLACE FUNCTION public.assign_role_on_profile_create()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth
AS $$
DECLARE
  v_role_name   TEXT;
  v_role_id     INTEGER;
  v_already_has_role BOOLEAN;
BEGIN

  -- ── Guard 1: Only proceed if this user does not already have a role ──
  SELECT EXISTS (
    SELECT 1 FROM public.user_roles WHERE user_id = NEW.user_id
  ) INTO v_already_has_role;

  IF v_already_has_role THEN
    RETURN NEW;
  END IF;

  -- ── Guard 2: On UPDATE, only proceed if school_id is now non-NULL ─────
  IF TG_OP = 'UPDATE' AND NEW.school_id IS NULL THEN
    RETURN NEW;
  END IF;

  -- ── Single read of app_metadata — no retry loop ──────────────────────
  SELECT COALESCE(raw_app_meta_data->>'role', '')
  INTO   v_role_name
  FROM   auth.users
  WHERE  id = NEW.user_id;

  IF v_role_name IS NULL OR v_role_name = '' THEN
    RAISE LOG 'assign_role_on_profile_create: role NULL in app_metadata for user %. Portal Step 4 UPDATE will retry via this trigger.', NEW.user_id;
    RETURN NEW;
  END IF;

  -- ── Look up role_id from roles_definition ─────────────────────────────
  SELECT role_id
  INTO   v_role_id
  FROM   public.roles_definition
  WHERE  LOWER(role_name) = LOWER(v_role_name)
  LIMIT  1;

  IF v_role_id IS NULL THEN
    RAISE LOG 'assign_role_on_profile_create: role "%" not found in roles_definition for user %',
      v_role_name, NEW.user_id;
    RETURN NEW;
  END IF;

  -- ── Insert role assignment ─────────────────────────────────────────────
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
    NEW.user_id
  )
  ON CONFLICT DO NOTHING;

  RAISE LOG 'assign_role_on_profile_create: assigned role "%" (id=%) to user % via TG_OP=%',
    v_role_name, v_role_id, NEW.user_id, TG_OP;

  RETURN NEW;

EXCEPTION WHEN OTHERS THEN
  RAISE LOG 'assign_role_on_profile_create: ERROR for user %: %', NEW.user_id, SQLERRM;
  RETURN NEW;
END;
$$;

-- ── Drop old trigger (INSERT only) and replace with INSERT OR UPDATE ────
DROP TRIGGER IF EXISTS assign_role_after_profile_create ON public.profiles;

CREATE TRIGGER assign_role_after_profile_create
  AFTER INSERT OR UPDATE ON public.profiles
  FOR EACH ROW
  EXECUTE FUNCTION public.assign_role_on_profile_create();


-- =============================================================================
-- FIX 3: audit_profile_changes() — NULL guard (consolidated here)
-- =============================================================================

CREATE OR REPLACE FUNCTION public.audit_profile_changes()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth
AS $$
DECLARE
  changes_json     JSONB;
  target_school_id INTEGER;
BEGIN

  IF (TG_OP = 'DELETE') THEN
    target_school_id := OLD.school_id;
  ELSE
    target_school_id := NEW.school_id;
  END IF;

  -- NULL GUARD: super_admin profiles have school_id=NULL.
  -- audit_logs partitions require school_id NOT NULL.
  -- Skip logging for platform-level accounts rather than crashing.
  IF target_school_id IS NULL THEN
    IF TG_OP = 'DELETE' THEN RETURN OLD;
    ELSE RETURN NEW;
    END IF;
  END IF;

  IF (TG_OP = 'DELETE') THEN
    INSERT INTO public.audit_logs (
      school_id, user_id, action, table_name, record_id, old_data, ip_address
    ) VALUES (
      OLD.school_id, auth.uid(), 'DELETE', 'profiles',
      OLD.user_id::TEXT, to_jsonb(OLD), inet_client_addr()
    );
    RETURN OLD;

  ELSIF (TG_OP = 'UPDATE') THEN
    changes_json := public.compute_jsonb_diff(to_jsonb(OLD), to_jsonb(NEW));
    IF changes_json = '{}'::jsonb THEN RETURN NEW; END IF;
    INSERT INTO public.audit_logs (
      school_id, user_id, action, table_name, record_id,
      old_data, new_data, changes, ip_address
    ) VALUES (
      NEW.school_id, auth.uid(), 'UPDATE', 'profiles',
      NEW.user_id::TEXT, to_jsonb(OLD), to_jsonb(NEW), changes_json, inet_client_addr()
    );
    RETURN NEW;

  ELSIF (TG_OP = 'INSERT') THEN
    INSERT INTO public.audit_logs (
      school_id, user_id, action, table_name, record_id, new_data, ip_address
    ) VALUES (
      NEW.school_id, auth.uid(), 'INSERT', 'profiles',
      NEW.user_id::TEXT, to_jsonb(NEW), inet_client_addr()
    );
    RETURN NEW;
  END IF;

  RETURN NULL;

EXCEPTION WHEN OTHERS THEN
  RAISE LOG 'audit_profile_changes: ERROR for user %: %',
    COALESCE(NEW.user_id::TEXT, OLD.user_id::TEXT), SQLERRM;
  IF TG_OP = 'DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
END;
$$;


-- =============================================================================
-- FIX 4: audit_trigger() — 3-strategy school_id resolution (consolidated)
-- =============================================================================

CREATE OR REPLACE FUNCTION public.audit_trigger()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  old_data_json    JSONB;
  new_data_json    JSONB;
  changes_json     JSONB;
  target_school_id INTEGER;
  record_id        TEXT;
  v_user_id        UUID;
BEGIN

  IF TG_OP = 'UPDATE' THEN
    old_data_json := to_jsonb(OLD);
    new_data_json := to_jsonb(NEW);
    IF old_data_json = new_data_json THEN RETURN NEW; END IF;
    changes_json := public.compute_jsonb_diff(old_data_json, new_data_json);
  ELSIF TG_OP = 'DELETE' THEN
    old_data_json := to_jsonb(OLD);
  ELSIF TG_OP = 'INSERT' THEN
    new_data_json := to_jsonb(NEW);
  END IF;

  -- Strategy A: record has its own school_id column
  BEGIN
    IF TG_OP = 'DELETE' THEN
      target_school_id := (old_data_json->>'school_id')::INTEGER;
    ELSE
      target_school_id := (new_data_json->>'school_id')::INTEGER;
    END IF;
  EXCEPTION WHEN OTHERS THEN
    target_school_id := NULL;
  END;

  -- Strategy B: no school_id on record — look up from profiles via user_id
  IF target_school_id IS NULL THEN
    BEGIN
      IF TG_OP = 'DELETE' THEN
        v_user_id := (old_data_json->>'user_id')::UUID;
      ELSE
        v_user_id := (new_data_json->>'user_id')::UUID;
      END IF;
      IF v_user_id IS NOT NULL THEN
        SELECT p.school_id INTO target_school_id
        FROM public.profiles p
        WHERE p.user_id = v_user_id
        LIMIT 1;
      END IF;
    EXCEPTION WHEN OTHERS THEN
      target_school_id := NULL;
    END;
  END IF;

  -- Strategy C: still NULL — platform-level record, skip audit logging
  IF target_school_id IS NULL THEN
    IF TG_OP = 'DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
  END IF;

  -- Resolve record_id
  BEGIN
    IF TG_OP = 'DELETE' THEN
      record_id := COALESCE(
        old_data_json->>'id', old_data_json->>'user_id',
        old_data_json->>'student_id', 'unknown'
      );
    ELSE
      record_id := COALESCE(
        new_data_json->>'id', new_data_json->>'user_id',
        new_data_json->>'student_id', 'unknown'
      );
    END IF;
  END;

  INSERT INTO public.audit_logs (
    school_id, user_id, action, table_name, record_id,
    old_data, new_data, changes, ip_address, user_agent
  ) VALUES (
    target_school_id,
    auth.uid(),
    TG_OP,
    TG_TABLE_NAME,
    record_id,
    old_data_json,
    new_data_json,
    changes_json,
    inet_client_addr(),
    current_setting('request.headers', true)::json->>'user-agent'
  );

  IF TG_OP = 'DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;

EXCEPTION WHEN OTHERS THEN
  RAISE LOG 'audit_trigger: failed on table % op %: %', TG_TABLE_NAME, TG_OP, SQLERRM;
  IF TG_OP = 'DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
END;
$$;


-- =============================================================================
-- IMMEDIATE BACKFILL: Assign roles to any user who has a profile with
-- school_id populated but no entry in user_roles yet.
-- =============================================================================

INSERT INTO public.user_roles (user_id, role_id, assigned_at, assigned_by)
SELECT
  au.id                        AS user_id,
  rd.role_id,
  NOW()                        AS assigned_at,
  au.id                        AS assigned_by
FROM auth.users au
JOIN public.profiles p ON p.user_id = au.id
JOIN public.roles_definition rd
  ON LOWER(rd.role_name) = LOWER(au.raw_app_meta_data->>'role')
WHERE
  NOT EXISTS (
    SELECT 1 FROM public.user_roles ur WHERE ur.user_id = au.id
  )
  AND au.raw_app_meta_data->>'role' IS NOT NULL
  AND au.raw_app_meta_data->>'role' != ''
ON CONFLICT DO NOTHING;


-- =============================================================================
-- VERIFICATION
-- =============================================================================

DO $$
DECLARE
  v_handle_no_sleep          BOOLEAN;
  v_assign_no_sleep          BOOLEAN;
  v_trigger_fires_on_update  BOOLEAN;
  v_audit_null_guard         BOOLEAN;
  v_audit_strategy_b         BOOLEAN;
  v_users_without_roles      INTEGER;
  v_users_without_profiles   INTEGER;
BEGIN
  -- Check handle_new_user has NO pg_sleep
  SELECT prosrc NOT LIKE '%pg_sleep%'
  INTO v_handle_no_sleep
  FROM pg_proc WHERE proname = 'handle_new_user';

  -- Check assign_role has NO pg_sleep
  SELECT prosrc NOT LIKE '%pg_sleep%'
  INTO v_assign_no_sleep
  FROM pg_proc WHERE proname = 'assign_role_on_profile_create';

  -- Check assign_role trigger fires on UPDATE
  SELECT EXISTS (
    SELECT 1 FROM pg_trigger t
    JOIN pg_class c ON c.oid = t.tgrelid
    WHERE t.tgname = 'assign_role_after_profile_create'
      AND c.relname = 'profiles'
      AND (t.tgtype & 20) = 20
  ) INTO v_trigger_fires_on_update;

  -- Check audit_profile_changes has NULL guard
  SELECT prosrc LIKE '%target_school_id IS NULL%'
  INTO v_audit_null_guard
  FROM pg_proc WHERE proname = 'audit_profile_changes';

  -- Check audit_trigger has Strategy B
  SELECT prosrc LIKE '%Strategy B%'
  INTO v_audit_strategy_b
  FROM pg_proc WHERE proname = 'audit_trigger';

  -- Count users with profiles but no role
  SELECT COUNT(*) INTO v_users_without_roles
  FROM public.profiles p
  WHERE NOT EXISTS (SELECT 1 FROM public.user_roles ur WHERE ur.user_id = p.user_id);

  -- Count auth.users with no profile
  SELECT COUNT(*) INTO v_users_without_profiles
  FROM auth.users au
  WHERE NOT EXISTS (SELECT 1 FROM public.profiles p WHERE p.user_id = au.id);

  RAISE NOTICE '';
  RAISE NOTICE '===== MIGRATION VERIFICATION =====';
  RAISE NOTICE 'handle_new_user: no pg_sleep     : % (expected true)', v_handle_no_sleep;
  RAISE NOTICE 'assign_role: no pg_sleep          : % (expected true)', v_assign_no_sleep;
  RAISE NOTICE 'assign_role fires on INSERT+UPDATE: % (expected true)', v_trigger_fires_on_update;
  RAISE NOTICE 'audit_profile NULL guard          : % (expected true)', v_audit_null_guard;
  RAISE NOTICE 'audit_trigger Strategy B          : % (expected true)', v_audit_strategy_b;
  RAISE NOTICE 'Profiles missing a role           : % (expected 0)', v_users_without_roles;
  RAISE NOTICE 'auth.users missing a profile      : % (expected 0)', v_users_without_profiles;
  RAISE NOTICE '===================================';

  IF v_users_without_roles = 0 AND v_users_without_profiles = 0 THEN
    RAISE NOTICE '✅ All users have profiles and roles. Pipeline is healthy.';
  ELSE
    RAISE WARNING '⚠ Some users still missing profiles or roles. Check counts above.';
  END IF;

  RAISE NOTICE '';
  RAISE NOTICE '*** REMINDER — Manual step required on every new DB instance ***';
  RAISE NOTICE 'Authentication → Auth Hooks → Custom Access Token';
  RAISE NOTICE '→ Postgres Function → public.custom_access_token_hook';
  RAISE NOTICE '';
END $$;

COMMIT;