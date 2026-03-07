# SQL Commands to Run — Full Cleanup + Migration Fixes

> **Run these in order in the Supabase SQL Editor (Dashboard → SQL Editor).**  
> Each section is a self-contained block. Copy-paste one at a time.

---

## STEP 1: CLEANUP — Delete all orphaned data from previous pipeline run

This removes all data created by the pipeline (school_id > 2), including
profiles, user_roles, students, teachers, classes, etc. It does NOT touch
auth.users — you must delete those separately via Step 2.

```sql
-- =====================================================================
-- STEP 1: CLEANUP DATABASE — Delete all pipeline-created data
-- =====================================================================
BEGIN;

-- 1a. Child tables with FK to students
DELETE FROM public.student_fee_discounts
WHERE student_id IN (SELECT student_id FROM public.students WHERE school_id > 2);

DELETE FROM public.student_contacts
WHERE student_id IN (SELECT student_id FROM public.students WHERE school_id > 2);

DELETE FROM public.class_history WHERE school_id > 2;

-- 1b. Exam mappings
DELETE FROM public.exam_class_mapping
WHERE exam_id IN (SELECT id FROM public.exams WHERE school_id > 2);

-- 1c. Students
DELETE FROM public.students WHERE school_id > 2;

-- 1d. Exams
DELETE FROM public.exams WHERE school_id > 2;

-- 1e. Class subjects (FK to classes)
DELETE FROM public.class_subjects
WHERE class_id IN (SELECT class_id FROM public.classes WHERE school_id > 2);

-- 1f. Classes
DELETE FROM public.classes WHERE school_id > 2;

-- 1g. Teachers
DELETE FROM public.teachers WHERE school_id > 2;

-- 1h. Subjects
DELETE FROM public.subjects WHERE school_id > 2;

-- 1i. Fee data
DELETE FROM public.class_fee_structure
WHERE class_id IN (SELECT class_id FROM public.classes WHERE school_id > 2);

DELETE FROM public.fee_template_components
WHERE template_id IN (SELECT template_id FROM public.fee_templates WHERE school_id > 2);

DELETE FROM public.fee_templates WHERE school_id > 2;
DELETE FROM public.fee_components WHERE school_id > 2;
DELETE FROM public.fee_terms WHERE school_id > 2;
DELETE FROM public.discounts WHERE school_id > 2;

-- 1j. School events / settings
DELETE FROM public.school_events WHERE school_id > 2;
DELETE FROM public.school_settings WHERE school_id > 2;

-- 1k. Academic years
DELETE FROM public.academic_years WHERE school_id > 2;

-- 1l. User roles for users with school_id > 2 profiles
DELETE FROM public.user_roles
WHERE user_id IN (SELECT user_id FROM public.profiles WHERE school_id > 2);

-- 1m. User preferences for users with school_id > 2 profiles
DELETE FROM public.user_preferences
WHERE user_id IN (SELECT user_id FROM public.profiles WHERE school_id > 2);

-- 1n. Also clean up NULL school_id profiles (from broken trigger)
DELETE FROM public.user_roles
WHERE user_id IN (SELECT user_id FROM public.profiles WHERE school_id IS NULL);

DELETE FROM public.user_preferences
WHERE user_id IN (SELECT user_id FROM public.profiles WHERE school_id IS NULL);

-- 1o. Profiles
DELETE FROM public.profiles WHERE school_id > 2;
DELETE FROM public.profiles WHERE school_id IS NULL;

-- 1p. AI quotas and modules for orphaned schools
DELETE FROM public.school_ai_quotas WHERE school_id > 2;
DELETE FROM public.school_modules WHERE school_id > 2;

-- 1q. Schools
DELETE FROM public.schools WHERE school_id > 2;

-- 1r. Reset the schools sequence to 3 (since 1 and 2 are reserved)
SELECT setval('public.schools_school_id_seq', 2, true);

COMMIT;

-- Verify cleanup
SELECT 'schools' AS tbl, count(*) FROM public.schools
UNION ALL SELECT 'profiles', count(*) FROM public.profiles
UNION ALL SELECT 'user_roles', count(*) FROM public.user_roles
UNION ALL SELECT 'students', count(*) FROM public.students
UNION ALL SELECT 'teachers', count(*) FROM public.teachers
UNION ALL SELECT 'classes', count(*) FROM public.classes
UNION ALL SELECT 'subjects', count(*) FROM public.subjects;
```

---

## STEP 2: Delete auth.users (pipeline-created accounts)

You **cannot** delete auth.users via SQL. Use the Supabase Admin API or run
the cleanup script. But first, run this to see what needs deleting:

```sql
-- Check how many @acadion.internal auth users exist
SELECT count(*) AS auth_users_to_delete
FROM auth.users
WHERE email LIKE '%@acadion.internal';
```

**Now run the cleanup script from your terminal:**

```bash
cd /Users/abhisheklgowda/Desktop/ACADIONAI/school_ingestion
python cleanup.py
```

This will delete all `@acadion.internal` auth users via the Supabase Admin API.

If cleanup.py doesn't work or you prefer, you can delete them one-by-one from 
**Supabase Dashboard → Authentication → Users** (filter by @acadion.internal).

After cleanup, verify:

```sql
SELECT count(*) AS remaining_auth_users FROM auth.users WHERE email LIKE '%@acadion.internal';
-- Expected: 0
```

---

## STEP 3: Apply migration fixes (the database is missing these)

These are the migrations from your local files that were never applied to the
preview database. Run them in order.

### 3A: Fix profiles.school_id nullable + Seed schools + Trigger + JWT Hook

```sql
-- =====================================================================
-- FROM: 20260221160000_handle_new_user_trigger_and_jwt_hook.sql
-- =====================================================================
BEGIN;

-- PART 1: Make profiles.school_id nullable (for super_admin)
ALTER TABLE public.profiles
  ALTER COLUMN school_id DROP NOT NULL;

-- PART 2: Seed the two foundation schools (idempotent)
INSERT INTO public.schools (school_id, name, email, city, state, country, is_active, is_suspended, configuration)
VALUES
  (1, 'AcadionAI Internal', 'platform@acadionai.com', 'Bengaluru', 'Karnataka', 'India', true, false,
   '{"type": "platform_internal", "note": "Developer and super_admin accounts"}'::jsonb),
  (2, 'Springfield Academy', 'admin@springfield.test', 'Bengaluru', 'Karnataka', 'India', true, false,
   '{"board": "CBSE", "type": "test_school", "note": "Used during development testing"}'::jsonb)
ON CONFLICT (school_id) DO UPDATE SET
  name = EXCLUDED.name, is_active = EXCLUDED.is_active;

-- Reset sequence so next school gets school_id=3
SELECT setval('public.schools_school_id_seq', 2, true);

-- PART 3: handle_new_user trigger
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
  v_school_id  := (NEW.raw_app_meta_data->>'school_id')::INTEGER;
  v_first_name := COALESCE(NEW.raw_user_meta_data->>'first_name', '');
  v_last_name  := COALESCE(NEW.raw_user_meta_data->>'last_name', '');

  INSERT INTO public.profiles (user_id, school_id, first_name, last_name, is_active, created_at, updated_at)
  VALUES (NEW.id, v_school_id, v_first_name, v_last_name, true, NOW(), NOW())
  ON CONFLICT (user_id) DO NOTHING;

  RETURN NEW;
EXCEPTION WHEN OTHERS THEN
  RAISE LOG 'handle_new_user: failed for user %: %', NEW.id, SQLERRM;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
  AFTER INSERT ON auth.users
  FOR EACH ROW
  EXECUTE FUNCTION public.handle_new_user();

-- PART 4: JWT access token hook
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

  SELECT rd.role_name INTO v_role_name
  FROM public.user_roles ur
  JOIN public.roles_definition rd ON rd.role_id = ur.role_id
  WHERE ur.user_id = v_user_id
  LIMIT 1;

  SELECT p.school_id, p.is_active INTO v_school_id, v_is_active
  FROM public.profiles p
  WHERE p.user_id = v_user_id;

  claims := event->'claims';
  claims := jsonb_set(claims, '{app_metadata}',
    jsonb_build_object(
      'app_role',  COALESCE(v_role_name, 'no_role'),
      'school_id', v_school_id,
      'is_active', COALESCE(v_is_active, false)
    )
  );

  RETURN jsonb_set(event, '{claims}', claims);
EXCEPTION WHEN OTHERS THEN
  RAISE LOG 'custom_access_token_hook error for user %: %', v_user_id, SQLERRM;
  RETURN event;
END;
$$;

GRANT EXECUTE ON FUNCTION public.custom_access_token_hook TO supabase_auth_admin;
REVOKE EXECUTE ON FUNCTION public.custom_access_token_hook FROM PUBLIC;

-- PART 5: Seed school_modules and school_ai_quotas
INSERT INTO public.school_modules (school_id, module_id, enabled, plan, enabled_at, auto_renew)
SELECT s.school_id, m.id, true, 'enterprise', NOW(), true
FROM public.schools s
CROSS JOIN public.modules m
WHERE s.school_id IN (1, 2)
ON CONFLICT DO NOTHING;

INSERT INTO public.school_ai_quotas (
  school_id, ai_credits_monthly, ai_requests_per_minute, concurrent_agent_jobs,
  monthly_limit_usd, usage_alert_threshold_pct, credits_used_current_month,
  usd_spent_current_month, auto_disable_on_limit
) VALUES
  (1, 999999, 200, 20, 99999.00, 99, 0, 0.00, false),
  (2, 50000,  60,  5,  500.00,  80, 0, 0.00, false)
ON CONFLICT (school_id) DO UPDATE SET
  ai_credits_monthly = EXCLUDED.ai_credits_monthly,
  monthly_limit_usd  = EXCLUDED.monthly_limit_usd;

COMMIT;
```

### 3B: Role model alignment (created_by + drop admin_school_access + RLS)

```sql
-- =====================================================================
-- FROM: 20260222120000_role_model_alignment.sql
-- =====================================================================
BEGIN;

-- Add created_by column
ALTER TABLE public.schools
  ADD COLUMN IF NOT EXISTS created_by UUID
  REFERENCES auth.users(id) ON DELETE SET NULL;

COMMENT ON COLUMN public.schools.created_by IS
  'UUID of the super_admin who created this school. NULL = platform-seeded.';

CREATE INDEX IF NOT EXISTS idx_schools_created_by
  ON public.schools(created_by)
  WHERE created_by IS NOT NULL;

-- Drop admin_school_access (binary model)
DROP TABLE IF EXISTS public.admin_school_access CASCADE;

-- Replace RLS on schools
DROP POLICY IF EXISTS "unified_schools_SELECT" ON public.schools;
DROP POLICY IF EXISTS "unified_schools_INSERT" ON public.schools;
DROP POLICY IF EXISTS "unified_schools_UPDATE" ON public.schools;
DROP POLICY IF EXISTS "unified_schools_DELETE" ON public.schools;
DROP POLICY IF EXISTS schools_select ON public.schools;
DROP POLICY IF EXISTS schools_insert ON public.schools;
DROP POLICY IF EXISTS schools_update ON public.schools;
DROP POLICY IF EXISTS schools_delete ON public.schools;

CREATE POLICY schools_select ON public.schools
  FOR SELECT USING (
    (created_by = auth.uid())
    OR (school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid()))
  );

CREATE POLICY schools_insert ON public.schools
  FOR INSERT WITH CHECK (
    EXISTS (SELECT 1 FROM public.user_roles ur JOIN public.roles_definition rd ON rd.role_id = ur.role_id
            WHERE ur.user_id = auth.uid() AND rd.role_name = 'super_admin')
  );

CREATE POLICY schools_update ON public.schools
  FOR UPDATE USING (
    (created_by = auth.uid())
    OR (school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        AND EXISTS (SELECT 1 FROM public.user_roles ur JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                    WHERE ur.user_id = auth.uid() AND rd.role_name = 'admin'))
  );

CREATE POLICY schools_delete ON public.schools
  FOR DELETE USING (created_by = auth.uid());

-- Auto-stamp created_by trigger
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

COMMIT;
```

### 3C: Fix RLS on school_settings + profiles

```sql
-- =====================================================================
-- FROM: 20260225120000_fix_rls_after_admin_access_drop.sql
-- =====================================================================
BEGIN;

-- school_settings
DROP POLICY IF EXISTS "unified_school_settings_SELECT" ON public.school_settings;
DROP POLICY IF EXISTS "unified_school_settings_INSERT" ON public.school_settings;
DROP POLICY IF EXISTS "unified_school_settings_UPDATE" ON public.school_settings;
DROP POLICY IF EXISTS "unified_school_settings_DELETE" ON public.school_settings;

CREATE POLICY school_settings_select ON public.school_settings
  FOR SELECT USING (
    (school_id IN (SELECT p.school_id FROM public.profiles p WHERE p.user_id = auth.uid()))
    OR (school_id IN (SELECT s.school_id FROM public.schools s WHERE s.created_by = auth.uid()))
  );

CREATE POLICY school_settings_insert ON public.school_settings
  FOR INSERT WITH CHECK (
    (EXISTS (SELECT 1 FROM public.user_roles ur JOIN public.roles_definition rd ON rd.role_id = ur.role_id
             JOIN public.profiles p ON p.user_id = ur.user_id
             WHERE ur.user_id = auth.uid() AND rd.role_name = 'admin' AND p.school_id = school_settings.school_id))
    OR (EXISTS (SELECT 1 FROM public.user_roles ur JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                JOIN public.schools s ON s.created_by = auth.uid()
                WHERE ur.user_id = auth.uid() AND rd.role_name = 'super_admin' AND s.school_id = school_settings.school_id))
  );

CREATE POLICY school_settings_update ON public.school_settings
  FOR UPDATE USING (
    (EXISTS (SELECT 1 FROM public.user_roles ur JOIN public.roles_definition rd ON rd.role_id = ur.role_id
             JOIN public.profiles p ON p.user_id = ur.user_id
             WHERE ur.user_id = auth.uid() AND rd.role_name = 'admin' AND p.school_id = school_settings.school_id))
    OR (EXISTS (SELECT 1 FROM public.user_roles ur JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                JOIN public.schools s ON s.created_by = auth.uid()
                WHERE ur.user_id = auth.uid() AND rd.role_name = 'super_admin' AND s.school_id = school_settings.school_id))
  );

CREATE POLICY school_settings_delete ON public.school_settings
  FOR DELETE USING (
    (EXISTS (SELECT 1 FROM public.user_roles ur JOIN public.roles_definition rd ON rd.role_id = ur.role_id
             JOIN public.profiles p ON p.user_id = ur.user_id
             WHERE ur.user_id = auth.uid() AND rd.role_name = 'admin' AND p.school_id = school_settings.school_id))
    OR (EXISTS (SELECT 1 FROM public.user_roles ur JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                JOIN public.schools s ON s.created_by = auth.uid()
                WHERE ur.user_id = auth.uid() AND rd.role_name = 'super_admin' AND s.school_id = school_settings.school_id))
  );

-- profiles
DROP POLICY IF EXISTS "unified_profiles_SELECT" ON public.profiles;
DROP POLICY IF EXISTS "unified_profiles_INSERT" ON public.profiles;
DROP POLICY IF EXISTS "unified_profiles_UPDATE" ON public.profiles;
DROP POLICY IF EXISTS "unified_profiles_DELETE" ON public.profiles;

CREATE POLICY profiles_select ON public.profiles
  FOR SELECT USING (
    (user_id = auth.uid())
    OR (school_id IN (SELECT p.school_id FROM public.profiles p WHERE p.user_id = auth.uid()) AND is_active = true)
    OR (school_id IN (SELECT s.school_id FROM public.schools s WHERE s.created_by = auth.uid()))
  );

CREATE POLICY profiles_insert ON public.profiles
  FOR INSERT WITH CHECK (
    (EXISTS (SELECT 1 FROM public.user_roles ur JOIN public.roles_definition rd ON rd.role_id = ur.role_id
             JOIN public.profiles p ON p.user_id = ur.user_id
             WHERE ur.user_id = auth.uid() AND rd.role_name = 'admin' AND p.school_id = profiles.school_id))
    OR (EXISTS (SELECT 1 FROM public.user_roles ur JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                JOIN public.schools s ON s.created_by = auth.uid()
                WHERE ur.user_id = auth.uid() AND rd.role_name = 'super_admin' AND s.school_id = profiles.school_id))
  );

CREATE POLICY profiles_update ON public.profiles
  FOR UPDATE USING (
    (EXISTS (SELECT 1 FROM public.user_roles ur JOIN public.roles_definition rd ON rd.role_id = ur.role_id
             JOIN public.profiles p ON p.user_id = ur.user_id
             WHERE ur.user_id = auth.uid() AND rd.role_name = 'admin' AND p.school_id = profiles.school_id))
    OR (EXISTS (SELECT 1 FROM public.user_roles ur JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                JOIN public.schools s ON s.created_by = auth.uid()
                WHERE ur.user_id = auth.uid() AND rd.role_name = 'super_admin' AND s.school_id = profiles.school_id))
  );

CREATE POLICY profiles_delete ON public.profiles
  FOR DELETE USING (
    (EXISTS (SELECT 1 FROM public.user_roles ur JOIN public.roles_definition rd ON rd.role_id = ur.role_id
             JOIN public.profiles p ON p.user_id = ur.user_id
             WHERE ur.user_id = auth.uid() AND rd.role_name = 'admin' AND p.school_id = profiles.school_id))
    OR (EXISTS (SELECT 1 FROM public.user_roles ur JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                JOIN public.schools s ON s.created_by = auth.uid()
                WHERE ur.user_id = auth.uid() AND rd.role_name = 'super_admin' AND s.school_id = profiles.school_id))
  );

-- Cleanup stale policy on dropped table
DO $$ BEGIN
  EXECUTE 'DROP POLICY IF EXISTS "view_own_access" ON public.admin_school_access';
EXCEPTION WHEN undefined_table THEN NULL;
END $$;

COMMIT;
```

### 3D: Auto-assign role on profile create

```sql
-- =====================================================================
-- FROM: 20260226000000_auto_assign_role_on_profile_create.sql
-- =====================================================================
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
  SELECT raw_app_meta_data->>'role' INTO v_role_name
  FROM auth.users WHERE id = NEW.user_id;

  IF v_role_name IS NULL OR v_role_name = '' THEN
    RAISE LOG 'assign_role_on_profile_create: no role in app_metadata for user %', NEW.user_id;
    RETURN NEW;
  END IF;

  SELECT role_id INTO v_role_id
  FROM public.roles_definition
  WHERE LOWER(role_name) = LOWER(v_role_name)
  LIMIT 1;

  IF v_role_id IS NULL THEN
    RAISE LOG 'assign_role_on_profile_create: role "%" not found for user %', v_role_name, NEW.user_id;
    RETURN NEW;
  END IF;

  v_assigned_by := NEW.user_id;

  INSERT INTO public.user_roles (user_id, role_id, assigned_at, assigned_by)
  VALUES (NEW.user_id, v_role_id, NOW(), v_assigned_by)
  ON CONFLICT DO NOTHING;

  RETURN NEW;
EXCEPTION WHEN OTHERS THEN
  RAISE LOG 'assign_role_on_profile_create: ERROR for user %: %', NEW.user_id, SQLERRM;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS assign_role_after_profile_create ON public.profiles;
CREATE TRIGGER assign_role_after_profile_create
  AFTER INSERT ON public.profiles
  FOR EACH ROW
  EXECUTE FUNCTION public.assign_role_on_profile_create();

COMMIT;
```

### 3E: Fix class_history trigger fallback

```sql
-- =====================================================================
-- FROM: 20260228120000_fix_class_history_trigger_school_id_fallback.sql
-- =====================================================================
BEGIN;

CREATE OR REPLACE FUNCTION public.record_class_history()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, auth
AS $$
DECLARE
    v_school_id INTEGER;
    v_academic_year_id INTEGER;
BEGIN
    v_school_id := COALESCE(
        (SELECT p.school_id FROM public.profiles p WHERE p.user_id = NEW.user_id),
        current_setting('app.current_school_id', true)::integer
    );

    IF v_school_id IS NULL THEN
        RAISE WARNING 'record_class_history: no school_id for user_id=%, skipping', NEW.user_id;
        RETURN NEW;
    END IF;

    SELECT id INTO v_academic_year_id
    FROM public.academic_years
    WHERE school_id = v_school_id AND is_active = TRUE
    LIMIT 1;

    IF v_academic_year_id IS NULL THEN
        RAISE WARNING 'record_class_history: no active academic year for school_id=%, skipping', v_school_id;
        RETURN NEW;
    END IF;

    UPDATE public.class_history SET is_current = FALSE
    WHERE student_id = NEW.student_id AND is_current = TRUE;

    IF NEW.current_class_id IS NOT NULL THEN
        INSERT INTO public.class_history (
            student_id, class_id, academic_year_id, school_id, moved_from_class_id, created_by
        ) VALUES (
            NEW.student_id, NEW.current_class_id, v_academic_year_id, v_school_id, OLD.current_class_id, auth.uid()
        );
    END IF;

    RETURN NEW;
END;
$$;

ALTER FUNCTION public.record_class_history() OWNER TO postgres;

COMMIT;
```

### 3F: Fix trigger chain race condition (supersedes 3A and 3D triggers)

```sql
-- =====================================================================
-- FROM: 20260301000000_fix_trigger_chain_race_condition.sql
-- This is the FINAL version of handle_new_user and assign_role triggers.
-- =====================================================================
BEGIN;

-- FIX 1: handle_new_user — single read, no pg_sleep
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
  v_school_id := (NEW.raw_app_meta_data->>'school_id')::INTEGER;
  v_role_name := COALESCE(NEW.raw_app_meta_data->>'role', '');

  IF v_role_name = '' THEN
    RAISE LOG 'handle_new_user: app_metadata role is NULL for user %. school_id=%. Portal Step 4 will correct if needed.',
      NEW.id, v_school_id;
  END IF;

  INSERT INTO public.profiles (user_id, school_id, first_name, last_name, is_active, created_at, updated_at)
  VALUES (NEW.id, v_school_id, v_first_name, v_last_name, true, NOW(), NOW())
  ON CONFLICT (user_id) DO NOTHING;

  RETURN NEW;
EXCEPTION WHEN OTHERS THEN
  RAISE LOG 'handle_new_user: ERROR for user %: %', NEW.id, SQLERRM;
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS on_auth_user_created ON auth.users;
CREATE TRIGGER on_auth_user_created
  AFTER INSERT ON auth.users
  FOR EACH ROW
  EXECUTE FUNCTION public.handle_new_user();

-- FIX 2: assign_role — fires on INSERT OR UPDATE, idempotent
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
  SELECT EXISTS (SELECT 1 FROM public.user_roles WHERE user_id = NEW.user_id)
  INTO v_already_has_role;

  IF v_already_has_role THEN RETURN NEW; END IF;

  IF TG_OP = 'UPDATE' AND NEW.school_id IS NULL THEN RETURN NEW; END IF;

  SELECT COALESCE(raw_app_meta_data->>'role', '')
  INTO v_role_name FROM auth.users WHERE id = NEW.user_id;

  IF v_role_name IS NULL OR v_role_name = '' THEN
    RAISE LOG 'assign_role_on_profile_create: role NULL for user %. Portal Step 4 UPDATE will retry.', NEW.user_id;
    RETURN NEW;
  END IF;

  SELECT role_id INTO v_role_id
  FROM public.roles_definition
  WHERE LOWER(role_name) = LOWER(v_role_name) LIMIT 1;

  IF v_role_id IS NULL THEN
    RAISE LOG 'assign_role_on_profile_create: role "%" not found for user %', v_role_name, NEW.user_id;
    RETURN NEW;
  END IF;

  INSERT INTO public.user_roles (user_id, role_id, assigned_at, assigned_by)
  VALUES (NEW.user_id, v_role_id, NOW(), NEW.user_id)
  ON CONFLICT DO NOTHING;

  RETURN NEW;
EXCEPTION WHEN OTHERS THEN
  RAISE LOG 'assign_role_on_profile_create: ERROR for user %: %', NEW.user_id, SQLERRM;
  RETURN NEW;
END;
$$;

-- Replace INSERT-only trigger with INSERT OR UPDATE
DROP TRIGGER IF EXISTS assign_role_after_profile_create ON public.profiles;
CREATE TRIGGER assign_role_after_profile_create
  AFTER INSERT OR UPDATE ON public.profiles
  FOR EACH ROW
  EXECUTE FUNCTION public.assign_role_on_profile_create();

-- FIX 3: audit_profile_changes with NULL guard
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
  IF (TG_OP = 'DELETE') THEN target_school_id := OLD.school_id;
  ELSE target_school_id := NEW.school_id;
  END IF;

  IF target_school_id IS NULL THEN
    IF TG_OP = 'DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
  END IF;

  IF (TG_OP = 'DELETE') THEN
    INSERT INTO public.audit_logs (school_id, user_id, action, table_name, record_id, old_data, ip_address)
    VALUES (OLD.school_id, auth.uid(), 'DELETE', 'profiles', OLD.user_id::TEXT, to_jsonb(OLD), inet_client_addr());
    RETURN OLD;
  ELSIF (TG_OP = 'UPDATE') THEN
    changes_json := public.compute_jsonb_diff(to_jsonb(OLD), to_jsonb(NEW));
    IF changes_json = '{}'::jsonb THEN RETURN NEW; END IF;
    INSERT INTO public.audit_logs (school_id, user_id, action, table_name, record_id, old_data, new_data, changes, ip_address)
    VALUES (NEW.school_id, auth.uid(), 'UPDATE', 'profiles', NEW.user_id::TEXT, to_jsonb(OLD), to_jsonb(NEW), changes_json, inet_client_addr());
    RETURN NEW;
  ELSIF (TG_OP = 'INSERT') THEN
    INSERT INTO public.audit_logs (school_id, user_id, action, table_name, record_id, new_data, ip_address)
    VALUES (NEW.school_id, auth.uid(), 'INSERT', 'profiles', NEW.user_id::TEXT, to_jsonb(NEW), inet_client_addr());
    RETURN NEW;
  END IF;
  RETURN NULL;
EXCEPTION WHEN OTHERS THEN
  RAISE LOG 'audit_profile_changes: ERROR for user %: %', COALESCE(NEW.user_id::TEXT, OLD.user_id::TEXT), SQLERRM;
  IF TG_OP = 'DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
END;
$$;

-- FIX 4: audit_trigger with 3-strategy school_id resolution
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
    old_data_json := to_jsonb(OLD); new_data_json := to_jsonb(NEW);
    IF old_data_json = new_data_json THEN RETURN NEW; END IF;
    changes_json := public.compute_jsonb_diff(old_data_json, new_data_json);
  ELSIF TG_OP = 'DELETE' THEN old_data_json := to_jsonb(OLD);
  ELSIF TG_OP = 'INSERT' THEN new_data_json := to_jsonb(NEW);
  END IF;

  -- Strategy A: record has school_id
  BEGIN
    IF TG_OP = 'DELETE' THEN target_school_id := (old_data_json->>'school_id')::INTEGER;
    ELSE target_school_id := (new_data_json->>'school_id')::INTEGER;
    END IF;
  EXCEPTION WHEN OTHERS THEN target_school_id := NULL;
  END;

  -- Strategy B: lookup from profiles via user_id
  IF target_school_id IS NULL THEN
    BEGIN
      IF TG_OP = 'DELETE' THEN v_user_id := (old_data_json->>'user_id')::UUID;
      ELSE v_user_id := (new_data_json->>'user_id')::UUID;
      END IF;
      IF v_user_id IS NOT NULL THEN
        SELECT p.school_id INTO target_school_id FROM public.profiles p WHERE p.user_id = v_user_id LIMIT 1;
      END IF;
    EXCEPTION WHEN OTHERS THEN target_school_id := NULL;
    END;
  END IF;

  -- Strategy C: still NULL → skip
  IF target_school_id IS NULL THEN
    IF TG_OP = 'DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
  END IF;

  BEGIN
    IF TG_OP = 'DELETE' THEN
      record_id := COALESCE(old_data_json->>'id', old_data_json->>'user_id', old_data_json->>'student_id', 'unknown');
    ELSE
      record_id := COALESCE(new_data_json->>'id', new_data_json->>'user_id', new_data_json->>'student_id', 'unknown');
    END IF;
  END;

  INSERT INTO public.audit_logs (school_id, user_id, action, table_name, record_id, old_data, new_data, changes, ip_address, user_agent)
  VALUES (target_school_id, auth.uid(), TG_OP, TG_TABLE_NAME, record_id, old_data_json, new_data_json, changes_json,
          inet_client_addr(), current_setting('request.headers', true)::json->>'user-agent');

  IF TG_OP = 'DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
EXCEPTION WHEN OTHERS THEN
  RAISE LOG 'audit_trigger: failed on table % op %: %', TG_TABLE_NAME, TG_OP, SQLERRM;
  IF TG_OP = 'DELETE' THEN RETURN OLD; ELSE RETURN NEW; END IF;
END;
$$;

COMMIT;
```

### 3G: Soft delete on teachers

```sql
-- =====================================================================
-- FROM: 20260302000000_add_soft_delete_to_teachers.sql
-- =====================================================================
BEGIN;

ALTER TABLE public.teachers ADD COLUMN IF NOT EXISTS is_deleted boolean NOT NULL DEFAULT false;
ALTER TABLE public.teachers ADD COLUMN IF NOT EXISTS deleted_at timestamp with time zone;
CREATE INDEX IF NOT EXISTS idx_teachers_is_deleted ON public.teachers (is_deleted);

COMMIT;
```

### 3H: Add cancelled to staff_leaves

```sql
-- =====================================================================
-- FROM: 20260302100000_add_cancelled_to_staff_leaves_status.sql
-- =====================================================================
BEGIN;

ALTER TABLE public.staff_leaves DROP CONSTRAINT IF EXISTS staff_leaves_status_check;
ALTER TABLE public.staff_leaves ADD CONSTRAINT staff_leaves_status_check
  CHECK (status::text = ANY (ARRAY['pending', 'approved', 'rejected', 'cancelled']::text[]));

COMMIT;
```

### 3I: Fix remaining RLS for teachers, timetable, classes, class_subjects, teaching_plan_templates

**This is long — copy the full content of the file:**
`supabase/migrations/20260303000000_fix_remaining_rls_admin_school_access.sql`

Run it as-is in the SQL editor.

### 3J: Fix grade_level constraint for pre-primary classes

```sql
-- =====================================================================
-- FROM: 20260306120000_fix_grade_level_constraint.sql
-- =====================================================================
BEGIN;

ALTER TABLE public.classes DROP CONSTRAINT IF EXISTS classes_grade_level_check;
ALTER TABLE public.classes ADD CONSTRAINT classes_grade_level_check
  CHECK (grade_level >= -2 AND grade_level <= 12);

COMMENT ON COLUMN public.classes.grade_level IS
  '-2=Nursery/Playgroup, -1=LKG (Junior KG), 0=UKG (Senior KG), 1-12=Class 1 through Class 12.';

COMMIT;
```

---

## STEP 4: Final sequence reset verification

```sql
-- Verify the schools sequence will give school_id=3 for the next INSERT
SELECT last_value, is_called FROM public.schools_school_id_seq;
-- Expected: last_value=2, is_called=true → next INSERT gets school_id=3

-- Verify only the 2 seed schools exist
SELECT school_id, name FROM public.schools ORDER BY school_id;
-- Expected: 1=AcadionAI Internal, 2=Springfield Academy

-- Verify no orphaned profiles exist
SELECT count(*) AS orphaned_profiles FROM public.profiles WHERE school_id > 2 OR school_id IS NULL;
-- Expected: 0
```

---

## STEP 5: Register the JWT Hook (Manual UI step)

Go to **Supabase Dashboard → Authentication → Auth Hooks → Add Hook**:
- Type: **Custom Access Token**
- Function type: **Postgres Function**
- Schema: **public**
- Function: **custom_access_token_hook**

---

## STEP 6: Re-run the pipeline

```bash
cd /Users/abhisheklgowda/Desktop/ACADIONAI/school_ingestion
python run.py --academic ../data_upload/data/School_Academic_Data_Template\ \(1\).xlsx --force
```

The pipeline will:
- Create a new school → gets `school_id=3` (next after seed schools 1 and 2)
- Every auth user gets `school_id=3` in their `app_metadata`
- The `handle_new_user` trigger creates a profile with `school_id=3`
- The pipeline's own `ON CONFLICT DO UPDATE SET school_id = EXCLUDED.school_id` ensures no NULL values
- The `assign_role_on_profile_create` trigger auto-assigns roles

---

## STEP 7: Verify after pipeline run

```sql
-- All profiles should have school_id=3 (except seed schools 1,2 if any)
SELECT school_id, count(*) FROM public.profiles GROUP BY school_id ORDER BY school_id;

-- No NULL school_id profiles
SELECT count(*) AS null_school_profiles FROM public.profiles WHERE school_id IS NULL;

-- Every user should have a role
SELECT count(*) AS users_without_role
FROM public.profiles p
WHERE NOT EXISTS (SELECT 1 FROM public.user_roles ur WHERE ur.user_id = p.user_id)
  AND p.school_id > 2;

-- Check school was created with sensible ID
SELECT school_id, name FROM public.schools WHERE school_id > 2;
```
