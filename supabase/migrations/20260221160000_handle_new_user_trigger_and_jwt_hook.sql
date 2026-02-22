-- =============================================================================
-- Migration: 20260221160000_handle_new_user_trigger_and_jwt_hook.sql
-- Project: AcadionAI
-- Apply to: BOTH preview (feat/core-tests) AND production (main) databases
-- =============================================================================
--
-- WHAT THIS MIGRATION DOES:
--
--   1. Fixes profiles.school_id — makes it nullable so super_admin
--      (AcadionAI developer accounts) can have a profile without a school.
--
--   2. Seeds two schools:
--      - school_id=1  "AcadionAI Internal" — for super_admin / dev accounts
--      - school_id=2  "Springfield Academy" — test school for all other roles
--      In production, real client schools are created via POST /schools API.
--
--   3. Creates handle_new_user() trigger function + trigger on auth.users.
--      This is the missing link — every new Supabase Auth user automatically
--      gets a profile row created in public.profiles.
--
--   4. Creates custom_access_token_hook() function that injects app_role
--      and school_id into every JWT. Required for require_role() to work.
--
--   5. Seeds school_modules and school_ai_quotas for the two schools above.
--
-- =============================================================================
-- CONFIRMED FROM TRIGGERS DOCUMENT (Get_all_triggers_mapping_table):
--   ✅ DOES exist:  create_user_preferences_trigger (profiles → user_preferences)
--   ✅ DOES exist:  audit_profiles_trigger
--   ✅ DOES exist:  update_profiles_updated_at
--   ❌ DOES NOT exist: on_auth_user_created (auth.users → profiles) ← WE ADD THIS
--   ❌ DOES NOT exist: custom_access_token_hook ← WE ADD THIS
-- =============================================================================
-- MANUAL STEP REQUIRED AFTER RUNNING (cannot be done via SQL, done in UI):
--   Preview DB:
--     Supabase Dashboard (feat/core-tests project) →
--     Authentication → Auth Hooks → Add Hook →
--     Custom Access Token → Postgres Function →
--     Schema: public | Function: custom_access_token_hook
--
--   Production DB:
--     Same steps on the main project dashboard.
-- =============================================================================

BEGIN;

-- =============================================================================
-- PART 1: FIX profiles.school_id NULLABLE
-- =============================================================================
-- WHY: profiles.school_id currently has NOT NULL constraint.
-- AcadionAI developer/super_admin accounts are PLATFORM-LEVEL — they are not
-- attached to any school. Their profile must exist (the JWT hook reads it) but
-- school_id should be NULL.
-- All other roles (admin, teacher, accountant etc.) MUST have a school_id.
-- =============================================================================

ALTER TABLE public.profiles
  ALTER COLUMN school_id DROP NOT NULL;


-- =============================================================================
-- PART 2: SEED THE TWO FOUNDATION SCHOOLS
-- =============================================================================
-- WHY: profiles.school_id is a FOREIGN KEY → schools.school_id.
-- The handle_new_user trigger reads school_id from app_metadata and writes it
-- to profiles. For that to work, the school must already exist in this table.
--
-- school_id=1: AcadionAI Internal — the "school" for developer/super_admin accounts.
--              This is OUR internal account, not a real client school.
-- school_id=2: Springfield Academy — the test school for testing all other roles.
--              Used during development/QA only.
--
-- In production, REAL client schools are created via the API:
--   POST /api/v1/core/schools (requires super_admin JWT)
-- They get auto-incremented IDs starting from 3 onwards (since we reserved 1 & 2).
-- =============================================================================

INSERT INTO public.schools (
  school_id,
  name,
  email,
  city,
  state,
  country,
  is_active,
  is_suspended,
  configuration
)
VALUES
  (
    1,
    'AcadionAI Internal',
    'platform@acadionai.com',
    'Bengaluru',
    'Karnataka',
    'India',
    true,
    false,
    '{"type": "platform_internal", "note": "Developer and super_admin accounts"}'::jsonb
  ),
  (
    2,
    'Springfield Academy',
    'admin@springfield.test',
    'Bengaluru',
    'Karnataka',
    'India',
    true,
    false,
    '{"board": "CBSE", "type": "test_school", "note": "Used during development testing"}'::jsonb
  )
ON CONFLICT (school_id) DO UPDATE SET
  name      = EXCLUDED.name,
  is_active = EXCLUDED.is_active;

-- Advance the sequence so the API-created schools don't collide with our reserved IDs
SELECT setval('schools_school_id_seq', 10);


-- =============================================================================
-- PART 3: THE handle_new_user TRIGGER
-- =============================================================================
--
-- WHAT IT IS:
--   A PostgreSQL trigger that fires automatically every time a new row is
--   inserted into auth.users. That INSERT happens whenever:
--   - A user signs up via your HTML auth page (supabase.auth.signUp)
--   - Your backend creates a user via the Supabase Admin API
--   - You create a user in the Supabase Dashboard → Auth → Users
--
-- WHAT IT DOES:
--   Reads school_id from raw_app_meta_data (which your backend OR you via curl
--   sets before/at user creation), then inserts a row into public.profiles
--   with that school_id. Also reads first_name/last_name from raw_user_meta_data
--   if provided.
--
-- WHY school_id comes from metadata (not from signup form):
--   The HTML signup page uses the anon key → cannot write school_id to profiles.
--   school_id is a backend/admin concern. Your backend (or curl) sets it in
--   raw_app_meta_data when calling the Supabase Admin API to create the user,
--   and this trigger reads it.
--
-- WHAT HAPPENS FOR super_admin:
--   When you create a super_admin user, you set:
--     "app_metadata": { "app_role": "super_admin", "school_id": null }
--   The trigger reads school_id = null → inserts profile with school_id = NULL.
--   This is now allowed because of the ALTER TABLE in PART 1.
--
-- CHAIN OF EVENTS after a user is created:
--   1. auth.users INSERT
--   2. ← handle_new_user fires → creates public.profiles row
--   3. ← create_user_preferences_trigger fires (already exists in prod) →
--        creates user_preferences row with defaults
--   That's it. Role assignment (user_roles) is NOT automatic — it is done
--   separately via SQL or API after the user is created.
--
-- =============================================================================

CREATE OR REPLACE FUNCTION public.handle_new_user()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth
AS $$
DECLARE
  v_school_id  INTEGER;
  v_first_name TEXT;
  v_last_name  TEXT;
BEGIN
  -- Read school_id that was set in app_metadata by your backend/curl.
  -- For super_admin this will be NULL — that is correct and intentional.
  v_school_id := (NEW.raw_app_meta_data->>'school_id')::INTEGER;

  -- Read optional name fields from user_metadata.
  -- These default to empty string if not provided.
  v_first_name := COALESCE(NEW.raw_user_meta_data->>'first_name', '');
  v_last_name  := COALESCE(NEW.raw_user_meta_data->>'last_name', '');

  -- Create the profile row.
  -- ON CONFLICT DO NOTHING makes this idempotent — safe to run multiple times.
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
  -- Log but don't fail the auth.users insert.
  -- A failed profile creation should NOT block user creation.
  RAISE LOG 'handle_new_user: failed to create profile for user %: %', NEW.id, SQLERRM;
  RETURN NEW;
END;
$$;


-- Attach the trigger to auth.users table.
-- AFTER INSERT ensures auth.users row is fully committed before we read NEW.id.
DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;

CREATE TRIGGER on_auth_user_created
  AFTER INSERT ON auth.users
  FOR EACH ROW
  EXECUTE FUNCTION public.handle_new_user();


-- =============================================================================
-- PART 4: THE custom_access_token_hook (JWT CLAIMS HOOK)
-- =============================================================================
--
-- WHAT IT IS:
--   A Supabase Auth Hook — a PostgreSQL function that Supabase calls every
--   single time it issues a JWT (i.e., every login and token refresh).
--
-- WHY YOU ABSOLUTELY NEED IT:
--   When a user logs in, Supabase issues a JWT. By default this JWT contains:
--     { "sub": "user-uuid", "role": "authenticated", "email": "..." }
--   It does NOT contain app_role or school_id.
--
--   Your FastAPI backend reads app_role and school_id from the JWT on EVERY
--   single API request:
--     - require_role(['admin']) → reads JWT app_metadata.app_role → 403 if missing
--     - School isolation → reads JWT app_metadata.school_id → scopes DB queries
--
--   WITHOUT this hook: every single API call returns 403. Nothing works.
--   WITH this hook: every JWT automatically contains the correct app_role
--   and school_id for that user, read live from the database.
--
-- HOW IT WORKS:
--   Supabase calls this function with the JWT event as JSONB input.
--   The function queries public.profiles (for school_id) and
--   public.user_roles + public.roles_definition (for role_name), then
--   injects them into the JWT claims under app_metadata.
--   Supabase signs the enriched JWT and returns it to the client.
--
-- WHY IT'S BETTER THAN curl-setting app_metadata:
--   - Always fresh: reads from DB on every login, never stale
--   - Automatic: no manual curl step needed for each user
--   - Role changes in DB are immediately reflected on next login
--   - No drift between DB state and JWT state
--
-- AFTER RUNNING THIS SQL, you must register the hook in the Dashboard UI:
--   Authentication → Auth Hooks → Custom Access Token →
--   Postgres Function → public.custom_access_token_hook
--   (This UI step is required — the function alone does nothing until registered)
--
-- =============================================================================

CREATE OR REPLACE FUNCTION public.custom_access_token_hook(event jsonb)
RETURNS jsonb
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = public
AS $$
DECLARE
  claims      jsonb;
  v_user_id   uuid;
  v_role_name text;
  v_school_id integer;
  v_is_active boolean;
BEGIN
  v_user_id := (event->>'user_id')::uuid;

  -- Get the user's role from user_roles + roles_definition.
  -- LIMIT 1 is defensive — the system is designed for one role per user.
  SELECT rd.role_name
  INTO   v_role_name
  FROM   public.user_roles ur
  JOIN   public.roles_definition rd ON rd.role_id = ur.role_id
  WHERE  ur.user_id = v_user_id
  LIMIT  1;

  -- Get school_id and is_active from profiles.
  SELECT p.school_id, p.is_active
  INTO   v_school_id, v_is_active
  FROM   public.profiles p
  WHERE  p.user_id = v_user_id;

  -- Start from the existing claims in the event.
  claims := event->'claims';

  -- Inject app_role and school_id into app_metadata.
  -- app_metadata is server-writable only — clients cannot tamper with it.
  claims := jsonb_set(
    claims,
    '{app_metadata}',
    jsonb_build_object(
      'app_role',  COALESCE(v_role_name, 'no_role'),
      'school_id', v_school_id,
      'is_active', COALESCE(v_is_active, false)
    )
  );

  RETURN jsonb_set(event, '{claims}', claims);

EXCEPTION WHEN OTHERS THEN
  -- On any error, return the unmodified event rather than blocking login.
  RAISE LOG 'custom_access_token_hook error for user %: %', v_user_id, SQLERRM;
  RETURN event;
END;
$$;

-- Only supabase_auth_admin (Supabase's internal auth worker) may call this.
GRANT EXECUTE ON FUNCTION public.custom_access_token_hook TO supabase_auth_admin;
REVOKE EXECUTE ON FUNCTION public.custom_access_token_hook FROM PUBLIC;


-- =============================================================================
-- PART 5: SEED school_modules AND school_ai_quotas FOR BOTH SCHOOLS
-- =============================================================================

-- Enable all platform modules for both schools (enterprise plan for testing)
INSERT INTO public.school_modules (school_id, module_id, enabled, plan, enabled_at, auto_renew)
SELECT
  s.school_id,
  m.id,
  true,
  'enterprise',
  NOW(),
  true
FROM public.schools s
CROSS JOIN public.modules m
WHERE s.school_id IN (1, 2)
ON CONFLICT DO NOTHING;

-- Generous AI quotas for both schools so no AI endpoint is blocked during testing
INSERT INTO public.school_ai_quotas (
  school_id,
  ai_credits_monthly,
  ai_requests_per_minute,
  concurrent_agent_jobs,
  monthly_limit_usd,
  usage_alert_threshold_pct,
  credits_used_current_month,
  usd_spent_current_month,
  auto_disable_on_limit
)
VALUES
  (1, 999999, 200, 20, 99999.00, 99, 0, 0.00, false),
  (2, 50000,  60,  5,  500.00,  80, 0, 0.00, false)
ON CONFLICT (school_id) DO UPDATE SET
  ai_credits_monthly = EXCLUDED.ai_credits_monthly,
  monthly_limit_usd  = EXCLUDED.monthly_limit_usd;


-- =============================================================================
-- VERIFICATION
-- =============================================================================

DO $$
DECLARE
  v_school_id_nullable text;
  v_trigger_exists     boolean;
  v_hook_exists        boolean;
BEGIN
  SELECT is_nullable INTO v_school_id_nullable
  FROM information_schema.columns
  WHERE table_schema = 'public'
    AND table_name   = 'profiles'
    AND column_name  = 'school_id';

  SELECT EXISTS (
    SELECT 1 FROM pg_trigger WHERE tgname = 'on_auth_user_created'
  ) INTO v_trigger_exists;

  SELECT EXISTS (
    SELECT 1 FROM pg_proc WHERE proname = 'custom_access_token_hook'
  ) INTO v_hook_exists;

  RAISE NOTICE '';
  RAISE NOTICE '===== MIGRATION VERIFICATION =====';
  RAISE NOTICE 'profiles.school_id nullable : % (expected YES)', v_school_id_nullable;
  RAISE NOTICE 'on_auth_user_created trigger: % (expected true)', v_trigger_exists;
  RAISE NOTICE 'custom_access_token_hook fn : % (expected true)', v_hook_exists;
  RAISE NOTICE 'schools seeded              : %', (SELECT COUNT(*) FROM public.schools WHERE school_id IN (1,2));
  RAISE NOTICE 'school_modules seeded       : %', (SELECT COUNT(*) FROM public.school_modules WHERE school_id IN (1,2));
  RAISE NOTICE 'school_ai_quotas seeded     : %', (SELECT COUNT(*) FROM public.school_ai_quotas WHERE school_id IN (1,2));
  RAISE NOTICE '===================================';
  RAISE NOTICE '';
  RAISE NOTICE '*** ACTION REQUIRED — cannot be done via SQL ***';
  RAISE NOTICE 'Go to Supabase Dashboard → Authentication → Auth Hooks';
  RAISE NOTICE '→ Add Hook → Custom Access Token → Postgres Function';
  RAISE NOTICE '→ Schema: public | Function: custom_access_token_hook';
  RAISE NOTICE 'Do this on BOTH preview and production projects.';
  RAISE NOTICE '';
END $$;

COMMIT;