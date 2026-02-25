-- =============================================================================
-- AcadionAI Preview Database Seed File
-- =============================================================================
-- PURPOSE: Seeds all reference/master data needed to test core endpoints.
--          Run this in the Supabase SQL Editor on your preview database,
--          OR paste it into supabase/seed.sql to run automatically on each
--          new preview branch.
--
-- WHAT THIS SEEDS:
--   1. roles_definition      — all 9 platform roles
--   2. modules               — all 7 platform modules  
--   3. schools               — 1 test school (Springfield Academy, school_id=1)
--   4. academic_years        — 1 active academic year for the test school
--   5. school_modules        — all modules enabled for the test school (enterprise)
--   6. school_ai_quotas      — generous AI quota for testing AI endpoints
--   7. school_settings       — default school settings
--
-- WHAT THIS DOES NOT SEED (created via auth + manual SQL per the Testing Guide):
--   - auth.users             — created via Supabase Dashboard / signup HTML
--   - profiles               — created automatically by trigger on auth signup
--   - user_roles             — assigned manually after user creation
--   - admin_school_access    — assigned manually for super_admin users
--
-- IDEMPOTENT: Safe to run multiple times. Uses ON CONFLICT DO NOTHING / DO UPDATE.
-- =============================================================================

BEGIN;

-- =============================================================================
-- 1. ROLES DEFINITION
-- =============================================================================
-- Matches the exact data in production (role_ids preserved for consistency).
-- The permissions JSONB is informational-only in the current MVP architecture.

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

-- Reset sequence to avoid conflicts after explicit ID inserts
SELECT setval('roles_definition_role_id_seq', (SELECT MAX(role_id) FROM public.roles_definition));


-- =============================================================================
-- 2. MODULES
-- =============================================================================
-- These are the platform-level module catalogue entries.
-- school_modules (per-school subscriptions) are seeded below after the school.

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

-- Reset sequence
SELECT setval('modules_id_seq', (SELECT MAX(id) FROM public.modules));


-- =============================================================================
-- 3. TEST SCHOOL
-- =============================================================================
-- school_id = 1  |  "Springfield Academy"
-- This is the anchor school for all testing. All test users will be assigned
-- to this school. Created with dummy but valid-format data.
--
-- NOTE: phone_number and email must pass the is_valid_phone / is_valid_email
-- check constraints defined in your DB functions.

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
  is_suspended
) VALUES (
  1,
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
  false
)
ON CONFLICT (school_id) DO UPDATE SET
  name       = EXCLUDED.name,
  is_active  = EXCLUDED.is_active;

-- Reset sequence
SELECT setval('schools_school_id_seq', (SELECT MAX(school_id) FROM public.schools));


-- =============================================================================
-- 4. ACADEMIC YEARS
-- =============================================================================
-- One active academic year for the test school.
-- Required by most academic endpoints (attendance, marks, exams, etc.)

INSERT INTO public.academic_years (id, school_id, name, start_date, end_date, is_active, meta_data)
VALUES (
  1,
  1,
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
-- Enable ALL modules for the test school on the 'enterprise' plan.
-- This ensures no module-gating blocks any endpoint during testing.

INSERT INTO public.school_modules (school_id, module_id, enabled, plan, enabled_at, auto_renew)
SELECT
  1,                -- test school
  m.id,             -- all modules
  true,
  'enterprise',
  now(),
  true
FROM public.modules m
ON CONFLICT DO NOTHING;


-- =============================================================================
-- 6. SCHOOL AI QUOTAS
-- =============================================================================
-- Generous limits so AI endpoints don't get blocked during testing.

INSERT INTO public.school_ai_quotas (
  school_id,
  ai_credits_monthly,
  ai_credits_daily,
  monthly_limit_usd,
  rpm_limit,
  is_active,
  credits_used_current_month,
  usd_spent_current_month
) VALUES (
  1,
  100000,   -- 100k monthly credits
  10000,    -- 10k daily credits
  500.00,   -- $500 USD monthly cap
  100,      -- 100 requests per minute
  true,
  0,
  0.00
)
ON CONFLICT (school_id) DO UPDATE SET
  ai_credits_monthly = EXCLUDED.ai_credits_monthly,
  is_active          = EXCLUDED.is_active;


-- =============================================================================
-- 7. SCHOOL SETTINGS
-- =============================================================================
-- Default settings for the test school.

INSERT INTO school_settings (
  school_id,
  setting_key,
  setting_value,
  description,
  is_encrypted,
  updated_at
)
VALUES
(
  1,
  'timezone',
  'Asia/Kolkata',
  'School timezone',
  false,
  NOW()
);
ON CONFLICT (school_id) DO UPDATE SET
  timezone = EXCLUDED.timezone,
  currency = EXCLUDED.currency;


-- =============================================================================
-- VERIFICATION QUERIES
-- =============================================================================
-- Run these after seeding to confirm everything is correct.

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
--
--  3. Run the role-assignment SQL from the Testing Guide (Section 4.4)
--     to insert into user_roles, update profiles.school_id, and
--     insert into admin_school_access (for super_admin only).
--
--  4. Update app_metadata for each user via the Supabase Admin API (curl)
--     using your SERVICE_ROLE_KEY so JWT carries app_role + school_id.
--
--  5. Log in via Thunder Client and collect tokens. Begin testing.
-- =============================================================================