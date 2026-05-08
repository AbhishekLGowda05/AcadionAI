-- =============================================================================
-- AcadionAI Preview Database Seed File
-- =============================================================================
-- PURPOSE: Seeds all reference/master data needed to test core endpoints.
--          Runs automatically on each new Supabase preview branch after
--          migrations have been applied.
--
-- ARCHITECTURE (two-school model, set by migration 20260221160000):
--   school_id=1  "AcadionAI Internal"   — platform/super_admin accounts
--   school_id=2  "Springfield Academy"  — test school for all other roles
--
-- WHAT THIS SEEDS:
--   1. roles_definition      — all 9 platform roles
--   2. modules               — all 7 platform modules
--   3. schools               — Springfield Academy (school_id=2) with full detail
--   4. academic_years        — 1 active academic year for the test school
--   5. school_modules        — all modules enabled for the test school (enterprise)
--   6. school_ai_quotas      — generous AI quota for testing AI endpoints
--   7. school_settings       — default school settings (key-value pairs)
--
-- WHAT THIS DOES NOT SEED (created via auth + trigger):
--   - auth.users             — created via Supabase Dashboard / signup HTML
--   - profiles               — created automatically by handle_new_user trigger
--   - user_roles             — assigned manually after user creation
--
-- IDEMPOTENT: Safe to run multiple times. Uses ON CONFLICT DO NOTHING / DO UPDATE.
-- =============================================================================

BEGIN;

-- =============================================================================
-- 1. ROLES DEFINITION
-- =============================================================================
-- Matches the exact data in production (role_ids preserved for consistency).

INSERT INTO public.roles_definition (role_id, role_name, description, permissions, is_system_role, created_at)
VALUES
  (1, 'super_admin',    'Platform-level administrator (Acadion staff)',  '[]'::jsonb, true,  '2026-02-05 08:16:38.392339+00'),
  (2, 'admin',          'School administrator/principal',                 '[]'::jsonb, true,  '2026-02-05 08:16:38.392339+00'),
  (3, 'teacher',        'Teaching staff',                                 '[]'::jsonb, true,  '2026-02-05 08:16:38.392339+00'),
  (4, 'parent',         'Parent or guardian',                             '[]'::jsonb, true,  '2026-02-05 08:16:38.392339+00'),
  (5, 'student',        'Student',                                        '[]'::jsonb, true,  '2026-02-05 08:16:38.392339+00'),
  (6, 'front_office',   'Front office staff',                             '[]'::jsonb, true,  '2026-02-05 08:16:38.392339+00'),
  (7, 'accountant',     'Finance department staff',                       '[]'::jsonb, true,  '2026-02-05 08:16:38.392339+00'),
  (8, 'librarian',      'Library staff',                                  '[]'::jsonb, false, '2026-02-05 08:16:38.392339+00'),
  (9, 'transport_admin','Transport department staff',                     '[]'::jsonb, false, '2026-02-05 08:16:38.392339+00')
ON CONFLICT (role_id) DO UPDATE SET
  role_name   = EXCLUDED.role_name,
  description = EXCLUDED.description;

SELECT setval('roles_definition_role_id_seq', (SELECT MAX(role_id) FROM public.roles_definition));


-- =============================================================================
-- 2. MODULES
-- =============================================================================

INSERT INTO public.modules (id, slug, name, description, category, base_cost_monthly, is_ai_powered, default_enabled)
VALUES
  (1, 'core',       'Core',            'Core school management — profiles, roles, settings',   'infrastructure', 0.00,   false, true),
  (2, 'academic',   'Academic',        'Classes, subjects, timetables, attendance, marks',      'academics',     999.00,  false, true),
  (3, 'finance',    'Finance',         'Fee management, invoicing, payments, accounting',       'finance',       799.00,  false, false),
  (4, 'lms',        'LMS',             'Learning management — courses, assignments, quizzes',   'learning',      599.00,  true,  false),
  (5, 'transport',  'Transport',       'Bus routes, driver management, vehicle tracking',       'operations',    399.00,  false, false),
  (6, 'library',    'Library',         'Book inventory, issue/return, catalogue management',    'operations',    299.00,  false, false),
  (7, 'ai_insights','AI Insights',     'AI-powered analytics, predictions, recommendations',   'ai',            499.00,  true,  false)
ON CONFLICT (id) DO UPDATE SET
  slug        = EXCLUDED.slug,
  name        = EXCLUDED.name,
  description = EXCLUDED.description;

SELECT setval('modules_id_seq', (SELECT MAX(id) FROM public.modules));


-- =============================================================================
-- 3. TEST SCHOOL (school_id=2 — Springfield Academy)
-- =============================================================================
-- school_id=1 (AcadionAI Internal) is created by migration 20260221160000.
-- This seed enriches school_id=2 with full address/config detail for testing.
--
-- phone_number and email must pass is_valid_phone / is_valid_email CHECK constraints.

INSERT INTO public.schools (
  school_id,
  name,
  address,
  city,
  state,
  postal_code,
  country,
  phone_number,
  email,
  website,
  configuration,
  is_active,
  is_suspended,
  school_code
) VALUES (
  2,
  'Springfield Academy',
  '123 Test Street, Electronic City',
  'Bengaluru',
  'Karnataka',
  '560100',
  'India',
  '+919876543210',
  'admin@springfield.test',
  'https://springfield.test',
  '{
    "board": "CBSE",
    "medium": "English",
    "school_type": "private",
    "affiliation_number": "TEST-001",
    "principal_name": "Test Principal",
    "established_year": 2020
  }'::jsonb,
  true,
  false,
  'SPRFLD'
)
ON CONFLICT (school_id) DO UPDATE SET
  name          = EXCLUDED.name,
  address       = EXCLUDED.address,
  phone_number  = EXCLUDED.phone_number,
  email         = EXCLUDED.email,
  configuration = EXCLUDED.configuration,
  is_active     = EXCLUDED.is_active,
  school_code   = COALESCE(public.schools.school_code, EXCLUDED.school_code);

SELECT setval('schools_school_id_seq', GREATEST(10, (SELECT MAX(school_id) FROM public.schools)));


-- =============================================================================
-- 4. ACADEMIC YEARS
-- =============================================================================
-- One active academic year for the test school (school_id=2).

INSERT INTO public.academic_years (id, school_id, name, start_date, end_date, is_active, meta_data)
VALUES (
  1,
  2,
  '2025-2026',
  '2025-06-01',
  '2026-03-31',
  true,
  '{"term_structure": "annual", "working_days": 220}'::jsonb
)
ON CONFLICT (id) DO UPDATE SET
  name      = EXCLUDED.name,
  is_active = EXCLUDED.is_active;

SELECT setval('academic_years_id_seq', (SELECT MAX(id) FROM public.academic_years));


-- =============================================================================
-- 5. SCHOOL MODULES
-- =============================================================================
-- Enable ALL modules for the test school on 'enterprise' plan.
-- Migration 20260221160000 already seeds modules for both schools, but this
-- ensures idempotent coverage if seed runs independently.

INSERT INTO public.school_modules (school_id, module_id, enabled, plan, enabled_at, auto_renew)
SELECT
  2,
  m.id,
  true,
  'enterprise',
  NOW(),
  true
FROM public.modules m
ON CONFLICT DO NOTHING;


-- =============================================================================
-- 6. SCHOOL AI QUOTAS
-- =============================================================================
-- Generous limits so AI endpoints don't get blocked during testing.
-- Column names match production schema (school_ai_quotas table).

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
) VALUES (
  2,
  100000,
  100,
  10,
  500.00,
  80,
  0,
  0.00,
  false
)
ON CONFLICT (school_id) DO UPDATE SET
  ai_credits_monthly     = EXCLUDED.ai_credits_monthly,
  ai_requests_per_minute = EXCLUDED.ai_requests_per_minute,
  monthly_limit_usd      = EXCLUDED.monthly_limit_usd,
  auto_disable_on_limit  = EXCLUDED.auto_disable_on_limit;


-- =============================================================================
-- 7. SCHOOL SETTINGS (key-value pairs)
-- =============================================================================
-- The school_settings table uses a key-value schema:
--   (school_id, setting_key) is UNIQUE  |  setting_value is JSONB
--
-- Each setting is a separate INSERT with ON CONFLICT on the composite key.

INSERT INTO public.school_settings (school_id, setting_key, setting_value, description, is_encrypted, updated_at)
VALUES (2, 'timezone', '"Asia/Kolkata"'::jsonb, 'School timezone (IANA identifier)', false, NOW())
ON CONFLICT (school_id, setting_key) DO UPDATE SET
  setting_value = EXCLUDED.setting_value,
  updated_at    = EXCLUDED.updated_at;

INSERT INTO public.school_settings (school_id, setting_key, setting_value, description, is_encrypted, updated_at)
VALUES (2, 'currency', '"INR"'::jsonb, 'Default currency code (ISO 4217)', false, NOW())
ON CONFLICT (school_id, setting_key) DO UPDATE SET
  setting_value = EXCLUDED.setting_value,
  updated_at    = EXCLUDED.updated_at;

INSERT INTO public.school_settings (school_id, setting_key, setting_value, description, is_encrypted, updated_at)
VALUES (2, 'academic_board', '"CBSE"'::jsonb, 'Board affiliation', false, NOW())
ON CONFLICT (school_id, setting_key) DO UPDATE SET
  setting_value = EXCLUDED.setting_value,
  updated_at    = EXCLUDED.updated_at;

INSERT INTO public.school_settings (school_id, setting_key, setting_value, description, is_encrypted, updated_at)
VALUES (2, 'attendance_mode', '"daily"'::jsonb, 'Attendance tracking mode: daily or period-wise', false, NOW())
ON CONFLICT (school_id, setting_key) DO UPDATE SET
  setting_value = EXCLUDED.setting_value,
  updated_at    = EXCLUDED.updated_at;

INSERT INTO public.school_settings (school_id, setting_key, setting_value, description, is_encrypted, updated_at)
VALUES (2, 'grading_system', '"percentage"'::jsonb, 'Default grading system: percentage, gpa, letter', false, NOW())
ON CONFLICT (school_id, setting_key) DO UPDATE SET
  setting_value = EXCLUDED.setting_value,
  updated_at    = EXCLUDED.updated_at;


-- =============================================================================
-- VERIFICATION
-- =============================================================================

DO $$
BEGIN
  RAISE NOTICE '=== SEED VERIFICATION ===';
  RAISE NOTICE 'roles_definition rows: %', (SELECT COUNT(*) FROM public.roles_definition);
  RAISE NOTICE 'modules rows: %',          (SELECT COUNT(*) FROM public.modules);
  RAISE NOTICE 'schools rows: %',          (SELECT COUNT(*) FROM public.schools);
  RAISE NOTICE 'academic_years rows: %',   (SELECT COUNT(*) FROM public.academic_years);
  RAISE NOTICE 'school_modules rows: %',   (SELECT COUNT(*) FROM public.school_modules);
  RAISE NOTICE 'school_ai_quotas rows: %', (SELECT COUNT(*) FROM public.school_ai_quotas);
  RAISE NOTICE 'school_settings rows: %',  (SELECT COUNT(*) FROM public.school_settings);
  RAISE NOTICE '=========================';
END $$;

COMMIT;

-- =============================================================================
-- NEXT STEPS AFTER SEEDING
-- =============================================================================
-- The reference data above is in place. Now create your test users:
--
--  1. Go to Supabase Dashboard → Auth → Users → "Invite User"
--     Create one account for each role:
--       superadmin@test.acadion  |  Admin@test.acadion  |  Teacher@test.acadion
--       Accountant@test.acadion  |  FrontOffice@test.acadion  |  Parent@test.acadion
--
--  2. After each user is created, note their UUID from the Auth dashboard.
--     The handle_new_user trigger will auto-create a profile row.
--
--  3. Run the role-assignment SQL from the Testing Guide (Section 4.4)
--     to insert into user_roles and update profiles.school_id.
--
--  4. The custom_access_token_hook (JWT hook) injects app_role + school_id
--     into every JWT automatically — no manual curl step needed.
--
--  5. Log in via Thunder Client and collect tokens. Begin testing.
-- =============================================================================
