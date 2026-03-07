COMMANDS THAT WERE RAN:


-- =============================================================================
-- AcadionAI — Data Verification Suite
-- Rainbow Global School ICSE
-- Run each block in Supabase SQL Editor and share the results.
-- =============================================================================
-- IMPORTANT: Replace the school_id value in the variable block below.
-- Find it by running: SELECT school_id, name FROM public.schools WHERE school_id > 2;
-- =============================================================================

-- ┌─────────────────────────────────────────────────────────────────────────┐
-- │ STEP 0 — Find your school_id first (run this alone)                    │
-- └─────────────────────────────────────────────────────────────────────────┘

SELECT school_id, name, email, city, created_at
FROM public.schools
WHERE school_id > 2
ORDER BY school_id DESC;

-- =========================================================================
-- BLOCK 1 — School + Academic Year
-- EXPECTED:
--   school name   = 'Rainbow Global School ICSE'
--   city          = 'Kampli'
--   state         = 'Karnataka'
--   email         = 'rainbowgroupofinstitutions@gmail.com'
--   academic_year = '2025-26'  (start: 2025-06-01, end: 2026-03-31)
-- =========================================================================

SELECT
  s.school_id,
  s.name                AS school_name,
  s.city,
  s.state,
  s.email,
  s.created_by,
  ay.name               AS academic_year,
  ay.start_date,
  ay.end_date,
  ay.is_active
FROM public.schools s
JOIN public.academic_years ay ON ay.school_id = s.school_id
WHERE s.school_id > 2
ORDER BY s.school_id;

-- =========================================================================
-- BLOCK 2 — Subjects
-- EXPECTED: exactly 8 subjects
--   English, Kannada, Hindi, Mathematics, Science,
--   Social Science, Computer Science, Physical Education
-- =========================================================================

SELECT
  subject_id,
  name,
  category,
  is_compulsory,
  language_level
FROM public.subjects
WHERE school_id > 2
ORDER BY name;

-- Count check
SELECT COUNT(*) AS subject_count,
       8        AS expected
FROM public.subjects WHERE school_id > 2;

-- =========================================================================
-- BLOCK 3 — Teachers + Auth Users
-- EXPECTED:
--   22 rows in teachers table (teaching staff only, not non-teaching)
--   22 rows in auth.users with @acadion.internal email for this school
--   22 rows in profiles with correct school_id
--   22 rows in user_roles with role = 'teacher'
--   All profiles.school_id = auth.users app_metadata school_id (NO NULLs)
-- =========================================================================

-- 3A: Teacher count in teachers table
SELECT COUNT(*) AS teacher_count,
       20        AS expected_teaching_only
FROM public.teachers t
JOIN public.profiles p ON p.user_id = t.user_id
WHERE p.school_id > 2;

-- 3B: All teacher auth users with profile match
SELECT
  au.email,
  au.raw_app_meta_data->>'school_id' AS auth_school_id,
  p.school_id                        AS profile_school_id,
  p.first_name,
  p.last_name,
  rd.role_name
FROM auth.users au
JOIN public.profiles p    ON p.user_id = au.id
JOIN public.user_roles ur ON ur.user_id = au.id
JOIN public.roles_definition rd ON rd.role_id = ur.role_id
WHERE au.email LIKE '%@acadion.internal'
  AND rd.role_name IN ('teacher', 'front_office')
ORDER BY p.first_name;

-- 3C: NULL school_id check — MUST return 0 rows
SELECT COUNT(*) AS null_profile_school_ids,
       0        AS expected
FROM auth.users au
JOIN public.profiles p ON p.user_id = au.id
WHERE au.email LIKE '%@acadion.internal'
  AND p.school_id IS NULL;

-- 3D: auth_school_id vs profile_school_id mismatch — MUST return 0 rows
SELECT COUNT(*) AS mismatched_school_ids,
       0        AS expected
FROM auth.users au
JOIN public.profiles p ON p.user_id = au.id
WHERE au.email LIKE '%@acadion.internal'
  AND (au.raw_app_meta_data->>'school_id')::int != p.school_id;

-- =========================================================================
-- BLOCK 4 — Classes
-- EXPECTED: 15 classes
--   Nursery-A, Junior KG-A, Senior KG-A,
--   1-A, 2-A, 2-B, 3-A, 4-A, 5-A, 6-A,
--   7-A, 8-A, 9-A, 10-A, 11-A
-- =========================================================================

SELECT
  c.class_id,
  c.grade_level,
  c.section,
  c.max_students,
  c.current_strength,
  p.first_name || ' ' || COALESCE(p.last_name, '') AS class_teacher_name
FROM public.classes c
LEFT JOIN public.profiles p ON p.user_id = (
  SELECT t.user_id FROM public.teachers t WHERE t.teacher_id = c.class_teacher_id LIMIT 1
)
WHERE c.school_id > 2
ORDER BY c.grade_level, c.section;

-- Count check
SELECT COUNT(*) AS class_count,
       15        AS expected
FROM public.classes WHERE school_id > 2;

-- =========================================================================
-- BLOCK 5 — Students + Auth Users
-- EXPECTED:
--   366 students in students table (all 366 from Excel — XI-A is now included)
--   366 rows in auth.users with @acadion.internal
--   366 profiles with correct school_id
--   Breakdown by class:
--     I-A=34, II-A=31, II-B=20, III-A=32, IV-A=33,
--     V-A=44, VI-A=31, VII-A=55, VIII-A=41, XI-A=45
-- =========================================================================

-- 5A: Total student count
SELECT COUNT(*) AS student_count,
       366       AS expected
FROM public.students st
JOIN public.profiles p ON p.user_id = st.user_id
WHERE p.school_id > 2;

-- 5B: Students per class (compare with expected breakdown above)
SELECT
  c.grade_level,
  c.section,
  COUNT(st.student_id) AS student_count
FROM public.classes c
LEFT JOIN public.students st ON st.class_id = c.class_id
WHERE c.school_id > 2
GROUP BY c.grade_level, c.section
ORDER BY c.grade_level, c.section;

-- 5C: Student auth user + profile school_id match — MUST return 0
SELECT COUNT(*) AS null_student_school_ids,
       0        AS expected
FROM public.students st
JOIN public.profiles p ON p.user_id = st.user_id
WHERE p.school_id IS NULL
  AND p.school_id > 0;

-- 5D: auth vs profile school_id mismatch for students — MUST return 0
SELECT COUNT(*) AS student_school_id_mismatches,
       0        AS expected
FROM auth.users au
JOIN public.profiles p ON p.user_id = au.id
JOIN public.user_roles ur ON ur.user_id = au.id
JOIN public.roles_definition rd ON rd.role_id = ur.role_id
WHERE rd.role_name = 'student'
  AND au.email LIKE '%@acadion.internal'
  AND (au.raw_app_meta_data->>'school_id')::int != p.school_id;

-- 5E: Students without a class_id (should be 0 — means pipeline skipped them)
SELECT COUNT(*) AS students_without_class,
       0        AS expected
FROM public.students st
JOIN public.profiles p ON p.user_id = st.user_id
WHERE st.class_id IS NULL
  AND p.school_id > 2;

-- =========================================================================
-- BLOCK 6 — Parents
-- EXPECTED:
--   359 parent users (359 students had a father_mobile in Excel)
--   Each has role = 'parent'
--   Each has school_id set correctly
-- =========================================================================

SELECT COUNT(*) AS parent_count
FROM public.user_roles ur
JOIN public.roles_definition rd ON rd.role_id = ur.role_id
JOIN public.profiles p ON p.user_id = ur.user_id
WHERE rd.role_name = 'parent'
  AND p.school_id > 2;

-- Parent auth users
SELECT COUNT(*) AS parent_auth_count
FROM auth.users au
JOIN public.user_roles ur ON ur.user_id = au.id
JOIN public.roles_definition rd ON rd.role_id = ur.role_id
JOIN public.profiles p ON p.user_id = au.id
WHERE rd.role_name = 'parent'
  AND p.school_id > 2;

-- =========================================================================
-- BLOCK 7 — Exams
-- EXPECTED: 6 exams
--   Unit Test - 1, Periodic Assessment - 1, Term - 1,
--   Unit Test - 2, Periodic Assessment - 2, Term - 2
-- =========================================================================

SELECT
  exam_id,
  name,
  passing_marks,
  start_date
FROM public.exams
WHERE school_id > 2
ORDER BY exam_id;

SELECT COUNT(*) AS exam_count,
       6        AS expected
FROM public.exams WHERE school_id > 2;

-- =========================================================================
-- BLOCK 8 — Holidays / Events
-- EXPECTED: 16 holidays
-- =========================================================================

SELECT
  title,
  start_date,
  description
FROM public.school_events
WHERE school_id > 2
ORDER BY start_date;

SELECT COUNT(*) AS holiday_count,
       16       AS expected
FROM public.school_events WHERE school_id > 2;

-- =========================================================================
-- BLOCK 9 — School Modules (auto-enabled by pipeline)
-- EXPECTED: 4 rows — academics, students, staff, finance — all enabled
-- =========================================================================

SELECT
  m.slug,
  m.name,
  sm.enabled,
  sm.plan
FROM public.school_modules sm
JOIN public.modules m ON m.id = sm.module_id
WHERE sm.school_id > 2
ORDER BY m.slug;

SELECT COUNT(*) AS modules_enabled,
       4        AS expected
FROM public.school_modules sm
JOIN public.modules m ON m.id = sm.module_id
WHERE sm.school_id > 2 AND sm.enabled = true;

-- =========================================================================
-- BLOCK 10 — Mehboob (school owner) profile check
-- EXPECTED:
--   school_id = <your pipeline school_id> (NOT NULL)
--   role = 'admin'
-- =========================================================================

SELECT
  p.user_id,
  p.first_name,
  p.last_name,
  p.school_id,
  au.email,
  string_agg(rd.role_name, ', ') AS roles
FROM public.profiles p
JOIN auth.users au ON au.id = p.user_id
LEFT JOIN public.user_roles ur ON ur.user_id = p.user_id
LEFT JOIN public.roles_definition rd ON rd.role_id = ur.role_id
WHERE p.user_id = 'ac89d6c5-9bed-4b1f-ad02-3fd1a0b676b8'
GROUP BY p.user_id, p.first_name, p.last_name, p.school_id, au.email;

-- =========================================================================
-- BLOCK 11 — Master summary (run last, share this output with me)
-- =========================================================================

SELECT
  'school'         AS entity,     COUNT(*) AS uploaded,  1   AS expected_from_excel
FROM public.schools WHERE school_id > 2
UNION ALL
SELECT 'academic_year',           COUNT(*), 1
FROM public.academic_years WHERE school_id > 2
UNION ALL
SELECT 'subject',                 COUNT(*), 8
FROM public.subjects WHERE school_id > 2
UNION ALL
SELECT 'class',                   COUNT(*), 15
FROM public.classes WHERE school_id > 2
UNION ALL
SELECT 'teacher (teaching only)', COUNT(*), 20
FROM public.teachers t JOIN public.profiles p ON p.user_id = t.user_id WHERE p.school_id > 2
UNION ALL
SELECT 'student',                 COUNT(*), 366
FROM public.students st JOIN public.profiles p ON p.user_id = st.user_id WHERE p.school_id > 2
UNION ALL
SELECT 'exam',                    COUNT(*), 6
FROM public.exams WHERE school_id > 2
UNION ALL
SELECT 'holiday',                 COUNT(*), 16
FROM public.school_events WHERE school_id > 2
UNION ALL
SELECT 'school_module (enabled)', COUNT(*), 4
FROM public.school_modules WHERE school_id > 2 AND enabled = true
UNION ALL
SELECT 'auth_users (acadion)',     COUNT(*), 388
FROM auth.users WHERE email LIKE '%@acadion.internal'
ORDER BY entity;



data:


[
  {
    "school_id": 13,
    "name": "Rainbow Global School ICSE",
    "email": "rainbowgroupofinstitutions@gmail.com",
    "city": "Kampli",
    "created_at": "2026-03-07 12:12:19.939714+00"
  }
]


[
  {
    "school_id": 13,
    "school_name": "Rainbow Global School ICSE",
    "city": "Kampli",
    "state": "Karnataka",
    "email": "rainbowgroupofinstitutions@gmail.com",
    "created_by": "62aa840f-984a-4c49-bc33-5a3402e7dcc6",
    "academic_year": "2025-26",
    "start_date": "2025-06-01",
    "end_date": "2026-03-31",
    "is_active": true
  }
]



[
  {
    "teacher_count": 20,
    "expected_teaching_only": 20
  }
]


[
  {
    "email": "arathi.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Arathi",
    "last_name": "",
    "role_name": "teacher"
  },
  {
    "email": "arju.saniya.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Arju",
    "last_name": "Saniya",
    "role_name": "teacher"
  },
  {
    "email": "ayesha.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Ayesha",
    "last_name": "",
    "role_name": "teacher"
  },
  {
    "email": "ayodi.somashekhar.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Ayodi",
    "last_name": "Somashekhar",
    "role_name": "teacher"
  },
  {
    "email": "b.durgalakshmi.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "B",
    "last_name": "DurgaLakshmi",
    "role_name": "front_office"
  },
  {
    "email": "bhavana.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Bhavana",
    "last_name": "",
    "role_name": "teacher"
  },
  {
    "email": "farhana.taj.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Farhana",
    "last_name": "Taj",
    "role_name": "teacher"
  },
  {
    "email": "intiyaz.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Intiyaz",
    "last_name": "",
    "role_name": "teacher"
  },
  {
    "email": "jadeppa.c.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Jadeppa",
    "last_name": "C",
    "role_name": "teacher"
  },
  {
    "email": "jyothi.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Jyothi",
    "last_name": "",
    "role_name": "teacher"
  },
  {
    "email": "k.manjula.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "K",
    "last_name": "Manjula",
    "role_name": "teacher"
  },
  {
    "email": "k.ruchitha.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "K",
    "last_name": "Ruchitha",
    "role_name": "teacher"
  },
  {
    "email": "nagraj.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Nagraj",
    "last_name": "",
    "role_name": "teacher"
  },
  {
    "email": "pavan.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Pavan",
    "last_name": "",
    "role_name": "front_office"
  },
  {
    "email": "priyanka.m.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Priyanka",
    "last_name": "R M",
    "role_name": "teacher"
  },
  {
    "email": "saniya.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Saniya",
    "last_name": "",
    "role_name": "teacher"
  },
  {
    "email": "santosha.halli.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Santosha",
    "last_name": "Halli",
    "role_name": "teacher"
  },
  {
    "email": "shehazadi.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Shehazadi",
    "last_name": "",
    "role_name": "teacher"
  },
  {
    "email": "t.pushpalatha.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "T",
    "last_name": "Pushpalatha",
    "role_name": "teacher"
  },
  {
    "email": "t.hanif.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "T",
    "last_name": "Mohammed Hanif",
    "role_name": "teacher"
  },
  {
    "email": "usha.vanaki.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Usha",
    "last_name": "Vanaki",
    "role_name": "teacher"
  },
  {
    "email": "vijay.kumar.13@acadion.internal",
    "auth_school_id": "13",
    "profile_school_id": 13,
    "first_name": "Vijay",
    "last_name": "kumar",
    "role_name": "teacher"
  }
]

[
  {
    "null_profile_school_ids": 0,
    "expected": 0
  }
]

[
  {
    "mismatched_school_ids": 0,
    "expected": 0
  }
]

[
  {
    "subject_count": 8,
    "expected": 8
  }
]


[
  {
    "class_count": 15,
    "expected": 15
  }
]


[
  {
    "student_count": 366,
    "expected": 366
  }
]


[
  {
    "grade_level": -2,
    "section": "A",
    "student_count": 0
  },
  {
    "grade_level": -1,
    "section": "A",
    "student_count": 0
  },
  {
    "grade_level": 0,
    "section": "A",
    "student_count": 0
  },
  {
    "grade_level": 1,
    "section": "A",
    "student_count": 34
  },
  {
    "grade_level": 2,
    "section": "A",
    "student_count": 31
  },
  {
    "grade_level": 2,
    "section": "B",
    "student_count": 20
  },
  {
    "grade_level": 3,
    "section": "A",
    "student_count": 32
  },
  {
    "grade_level": 4,
    "section": "A",
    "student_count": 33
  },
  {
    "grade_level": 5,
    "section": "A",
    "student_count": 44
  },
  {
    "grade_level": 6,
    "section": "A",
    "student_count": 31
  },
  {
    "grade_level": 7,
    "section": "A",
    "student_count": 55
  },
  {
    "grade_level": 8,
    "section": "A",
    "student_count": 41
  },
  {
    "grade_level": 9,
    "section": "A",
    "student_count": 0
  },
  {
    "grade_level": 10,
    "section": "A",
    "student_count": 0
  },
  {
    "grade_level": 11,
    "section": "A",
    "student_count": 45
  }
]

[
  {
    "null_student_school_ids": 0,
    "expected": 0
  }
]

[
  {
    "student_school_id_mismatches": 0,
    "expected": 0
  }
]

[
  {
    "students_without_class": 0,
    "expected": 0
  }
]



[
  {
    "parent_auth_count": 364
  }
]


[
  {
    "exam_count": 6,
    "expected": 6
  }
]

[
  {
    "holiday_count": 16,
    "expected": 16
  }
]

[
  {
    "modules_enabled": 3,
    "expected": 4
  }
]

[
  {
    "id": 1,
    "slug": "core",
    "name": "Core",
    "description": "Core school management — profiles, roles, settings",
    "category": "infrastructure",
    "base_cost_monthly": "0.00",
    "is_ai_powered": false,
    "default_enabled": true,
    "created_at": "2026-03-06 07:39:16.672516+00"
  },
  {
    "id": 2,
    "slug": "academic",
    "name": "Academic",
    "description": "Classes, subjects, timetables, attendance, marks",
    "category": "academics",
    "base_cost_monthly": "999.00",
    "is_ai_powered": false,
    "default_enabled": true,
    "created_at": "2026-03-06 07:39:16.672516+00"
  },
  {
    "id": 3,
    "slug": "finance",
    "name": "Finance",
    "description": "Fee management, invoicing, payments, accounting",
    "category": "finance",
    "base_cost_monthly": "799.00",
    "is_ai_powered": false,
    "default_enabled": false,
    "created_at": "2026-03-06 07:39:16.672516+00"
  },
  {
    "id": 4,
    "slug": "lms",
    "name": "LMS",
    "description": "Learning management — courses, assignments, quizzes",
    "category": "learning",
    "base_cost_monthly": "599.00",
    "is_ai_powered": true,
    "default_enabled": false,
    "created_at": "2026-03-06 07:39:16.672516+00"
  },
  {
    "id": 5,
    "slug": "transport",
    "name": "Transport",
    "description": "Bus routes, driver management, vehicle tracking",
    "category": "operations",
    "base_cost_monthly": "399.00",
    "is_ai_powered": false,
    "default_enabled": false,
    "created_at": "2026-03-06 07:39:16.672516+00"
  },
  {
    "id": 6,
    "slug": "library",
    "name": "Library",
    "description": "Book inventory, issue/return, catalogue management",
    "category": "operations",
    "base_cost_monthly": "299.00",
    "is_ai_powered": false,
    "default_enabled": false,
    "created_at": "2026-03-06 07:39:16.672516+00"
  },
  {
    "id": 7,
    "slug": "ai_insights",
    "name": "AI Insights",
    "description": "AI-powered analytics, predictions, recommendations",
    "category": "ai",
    "base_cost_monthly": "499.00",
    "is_ai_powered": true,
    "default_enabled": false,
    "created_at": "2026-03-06 07:39:16.672516+00"
  }
]



[
  {
    "id": 1,
    "school_id": 2,
    "module_id": 1,
    "enabled": true,
    "plan": "enterprise",
    "settings": {},
    "enabled_at": "2026-03-06 07:39:16.672516+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": null,
    "created_at": "2026-03-06 07:39:16.672516+00",
    "updated_at": "2026-03-06 07:39:16.672516+00"
  },
  {
    "id": 2,
    "school_id": 2,
    "module_id": 2,
    "enabled": true,
    "plan": "enterprise",
    "settings": {},
    "enabled_at": "2026-03-06 07:39:16.672516+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": null,
    "created_at": "2026-03-06 07:39:16.672516+00",
    "updated_at": "2026-03-06 07:39:16.672516+00"
  },
  {
    "id": 3,
    "school_id": 2,
    "module_id": 3,
    "enabled": true,
    "plan": "enterprise",
    "settings": {},
    "enabled_at": "2026-03-06 07:39:16.672516+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": null,
    "created_at": "2026-03-06 07:39:16.672516+00",
    "updated_at": "2026-03-06 07:39:16.672516+00"
  },
  {
    "id": 4,
    "school_id": 2,
    "module_id": 4,
    "enabled": true,
    "plan": "enterprise",
    "settings": {},
    "enabled_at": "2026-03-06 07:39:16.672516+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": null,
    "created_at": "2026-03-06 07:39:16.672516+00",
    "updated_at": "2026-03-06 07:39:16.672516+00"
  },
  {
    "id": 5,
    "school_id": 2,
    "module_id": 5,
    "enabled": true,
    "plan": "enterprise",
    "settings": {},
    "enabled_at": "2026-03-06 07:39:16.672516+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": null,
    "created_at": "2026-03-06 07:39:16.672516+00",
    "updated_at": "2026-03-06 07:39:16.672516+00"
  },
  {
    "id": 6,
    "school_id": 2,
    "module_id": 6,
    "enabled": true,
    "plan": "enterprise",
    "settings": {},
    "enabled_at": "2026-03-06 07:39:16.672516+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": null,
    "created_at": "2026-03-06 07:39:16.672516+00",
    "updated_at": "2026-03-06 07:39:16.672516+00"
  },
  {
    "id": 7,
    "school_id": 2,
    "module_id": 7,
    "enabled": true,
    "plan": "enterprise",
    "settings": {},
    "enabled_at": "2026-03-06 07:39:16.672516+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": null,
    "created_at": "2026-03-06 07:39:16.672516+00",
    "updated_at": "2026-03-06 07:39:16.672516+00"
  },
  {
    "id": 8,
    "school_id": 1,
    "module_id": 1,
    "enabled": true,
    "plan": "enterprise",
    "settings": {},
    "enabled_at": "2026-03-06 11:59:22.559447+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": null,
    "created_at": "2026-03-06 11:59:22.559447+00",
    "updated_at": "2026-03-06 11:59:22.559447+00"
  },
  {
    "id": 10,
    "school_id": 1,
    "module_id": 2,
    "enabled": true,
    "plan": "enterprise",
    "settings": {},
    "enabled_at": "2026-03-06 11:59:22.559447+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": null,
    "created_at": "2026-03-06 11:59:22.559447+00",
    "updated_at": "2026-03-06 11:59:22.559447+00"
  },
  {
    "id": 12,
    "school_id": 1,
    "module_id": 3,
    "enabled": true,
    "plan": "enterprise",
    "settings": {},
    "enabled_at": "2026-03-06 11:59:22.559447+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": null,
    "created_at": "2026-03-06 11:59:22.559447+00",
    "updated_at": "2026-03-06 11:59:22.559447+00"
  },
  {
    "id": 14,
    "school_id": 1,
    "module_id": 4,
    "enabled": true,
    "plan": "enterprise",
    "settings": {},
    "enabled_at": "2026-03-06 11:59:22.559447+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": null,
    "created_at": "2026-03-06 11:59:22.559447+00",
    "updated_at": "2026-03-06 11:59:22.559447+00"
  },
  {
    "id": 16,
    "school_id": 1,
    "module_id": 5,
    "enabled": true,
    "plan": "enterprise",
    "settings": {},
    "enabled_at": "2026-03-06 11:59:22.559447+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": null,
    "created_at": "2026-03-06 11:59:22.559447+00",
    "updated_at": "2026-03-06 11:59:22.559447+00"
  },
  {
    "id": 18,
    "school_id": 1,
    "module_id": 6,
    "enabled": true,
    "plan": "enterprise",
    "settings": {},
    "enabled_at": "2026-03-06 11:59:22.559447+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": null,
    "created_at": "2026-03-06 11:59:22.559447+00",
    "updated_at": "2026-03-06 11:59:22.559447+00"
  },
  {
    "id": 20,
    "school_id": 1,
    "module_id": 7,
    "enabled": true,
    "plan": "enterprise",
    "settings": {},
    "enabled_at": "2026-03-06 11:59:22.559447+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": null,
    "created_at": "2026-03-06 11:59:22.559447+00",
    "updated_at": "2026-03-06 11:59:22.559447+00"
  },
  {
    "id": 34,
    "school_id": 13,
    "module_id": 2,
    "enabled": true,
    "plan": "basic",
    "settings": {},
    "enabled_at": "2026-03-07 12:12:19.939714+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": "62aa840f-984a-4c49-bc33-5a3402e7dcc6",
    "created_at": "2026-03-07 12:12:19.939714+00",
    "updated_at": "2026-03-07 12:12:19.939714+00"
  },
  {
    "id": 35,
    "school_id": 13,
    "module_id": 1,
    "enabled": true,
    "plan": "basic",
    "settings": {},
    "enabled_at": "2026-03-07 12:12:19.939714+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": "62aa840f-984a-4c49-bc33-5a3402e7dcc6",
    "created_at": "2026-03-07 12:12:19.939714+00",
    "updated_at": "2026-03-07 12:12:19.939714+00"
  },
  {
    "id": 36,
    "school_id": 13,
    "module_id": 3,
    "enabled": true,
    "plan": "basic",
    "settings": {},
    "enabled_at": "2026-03-07 12:12:19.939714+00",
    "expires_at": null,
    "auto_renew": true,
    "enabled_by": "62aa840f-984a-4c49-bc33-5a3402e7dcc6",
    "created_at": "2026-03-07 12:12:19.939714+00",
    "updated_at": "2026-03-07 12:12:19.939714+00"
  }
]


[
  {
    "user_id": "ac89d6c5-9bed-4b1f-ad02-3fd1a0b676b8",
    "first_name": "Mehboob",
    "last_name": "Basha",
    "school_id": null,
    "email": "rainbowgroupofinstitutions@gmail.com",
    "roles": null
  }
]



[
  {
    "entity": "academic_year",
    "uploaded": 1,
    "expected_from_excel": 1
  },
  {
    "entity": "auth_users (acadion)",
    "uploaded": 752,
    "expected_from_excel": 388
  },
  {
    "entity": "class",
    "uploaded": 15,
    "expected_from_excel": 15
  },
  {
    "entity": "exam",
    "uploaded": 6,
    "expected_from_excel": 6
  },
  {
    "entity": "holiday",
    "uploaded": 16,
    "expected_from_excel": 16
  },
  {
    "entity": "school",
    "uploaded": 1,
    "expected_from_excel": 1
  },
  {
    "entity": "school_module (enabled)",
    "uploaded": 3,
    "expected_from_excel": 4
  },
  {
    "entity": "student",
    "uploaded": 366,
    "expected_from_excel": 366
  },
  {
    "entity": "subject",
    "uploaded": 8,
    "expected_from_excel": 8
  },
  {
    "entity": "teacher (teaching only)",
    "uploaded": 20,
    "expected_from_excel": 20
  }
]