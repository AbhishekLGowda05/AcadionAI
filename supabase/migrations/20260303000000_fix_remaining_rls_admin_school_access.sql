-- ================================================================
-- Migration: Fix Remaining RLS Policies Referencing admin_school_access
-- Date: 2026-03-03
-- Author: AcadionAI Backend Engineering
-- Purpose: Replace all RLS policies on teachers, timetable, classes,
--          class_subjects, and teaching_plan_templates that still
--          reference the dropped admin_school_access table.
--
--   Migration 20260222120000 dropped admin_school_access.
--   Migration 20260225120000 fixed schools, school_settings, profiles.
--   This migration fixes the remaining 5 tables that have stale
--   unified_* policies referencing admin_school_access.
--
--   Binary role model pattern (matches 20260225120000):
--     super_admin → school_id IN (SELECT school_id FROM schools WHERE created_by = auth.uid())
--     admin/other → school_id IN (SELECT school_id FROM profiles WHERE user_id = auth.uid())
--
-- KNOWN DEBT: 19+ additional tables still have admin_school_access
--   references in their RLS policies (inventory, library, payroll,
--   transport, etc.). These are safe today because the backend uses
--   service_role (bypasses RLS). A future migration should convert
--   them if direct-client access is ever enabled.
-- ================================================================

BEGIN;

-- ════════════════════════════════════════════════════════════════
-- PART 1: TEACHERS
-- ════════════════════════════════════════════════════════════════

DROP POLICY IF EXISTS "unified_teachers_SELECT" ON public.teachers;
DROP POLICY IF EXISTS "unified_teachers_INSERT" ON public.teachers;
DROP POLICY IF EXISTS "unified_teachers_UPDATE" ON public.teachers;
DROP POLICY IF EXISTS "unified_teachers_DELETE" ON public.teachers;

-- Idempotent: drop new-style if replaying
DROP POLICY IF EXISTS teachers_select ON public.teachers;
DROP POLICY IF EXISTS teachers_insert ON public.teachers;
DROP POLICY IF EXISTS teachers_update ON public.teachers;
DROP POLICY IF EXISTS teachers_delete ON public.teachers;

-- SELECT: own row, same school, or super_admin's schools
CREATE POLICY teachers_select ON public.teachers
  FOR SELECT USING (
    -- Teacher can see their own row
    (user_id = auth.uid())
    OR
    -- Same school (any authenticated user)
    (school_id IN (
      SELECT p.school_id FROM public.profiles p
      WHERE p.user_id = auth.uid()
    ))
    OR
    -- super_admin sees teachers in schools they created
    (school_id IN (
      SELECT s.school_id FROM public.schools s
      WHERE s.created_by = auth.uid()
    ))
  );

-- INSERT: admin/front_office of same school, or super_admin
CREATE POLICY teachers_insert ON public.teachers
  FOR INSERT WITH CHECK (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name IN ('admin', 'front_office')
        AND p.school_id = teachers.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = teachers.school_id
    ))
  );

-- UPDATE: admin/front_office of same school, or super_admin
CREATE POLICY teachers_update ON public.teachers
  FOR UPDATE USING (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name IN ('admin', 'front_office')
        AND p.school_id = teachers.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = teachers.school_id
    ))
  );

-- DELETE: admin/front_office of same school, or super_admin
CREATE POLICY teachers_delete ON public.teachers
  FOR DELETE USING (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name IN ('admin', 'front_office')
        AND p.school_id = teachers.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = teachers.school_id
    ))
  );


-- ════════════════════════════════════════════════════════════════
-- PART 2: TIMETABLE
-- ════════════════════════════════════════════════════════════════

DROP POLICY IF EXISTS "unified_timetable_SELECT" ON public.timetable;
DROP POLICY IF EXISTS "unified_timetable_INSERT" ON public.timetable;
DROP POLICY IF EXISTS "unified_timetable_UPDATE" ON public.timetable;
DROP POLICY IF EXISTS "unified_timetable_DELETE" ON public.timetable;

DROP POLICY IF EXISTS timetable_select ON public.timetable;
DROP POLICY IF EXISTS timetable_insert ON public.timetable;
DROP POLICY IF EXISTS timetable_update ON public.timetable;
DROP POLICY IF EXISTS timetable_delete ON public.timetable;

-- SELECT: same school or super_admin's schools
CREATE POLICY timetable_select ON public.timetable
  FOR SELECT USING (
    (school_id IN (
      SELECT p.school_id FROM public.profiles p
      WHERE p.user_id = auth.uid()
    ))
    OR
    (school_id IN (
      SELECT s.school_id FROM public.schools s
      WHERE s.created_by = auth.uid()
    ))
  );

-- INSERT: admin of same school, or super_admin
CREATE POLICY timetable_insert ON public.timetable
  FOR INSERT WITH CHECK (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'admin'
        AND p.school_id = timetable.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = timetable.school_id
    ))
  );

-- UPDATE: admin of same school, or super_admin
CREATE POLICY timetable_update ON public.timetable
  FOR UPDATE USING (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'admin'
        AND p.school_id = timetable.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = timetable.school_id
    ))
  );

-- DELETE: admin of same school, or super_admin
CREATE POLICY timetable_delete ON public.timetable
  FOR DELETE USING (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'admin'
        AND p.school_id = timetable.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = timetable.school_id
    ))
  );


-- ════════════════════════════════════════════════════════════════
-- PART 3: CLASSES
-- ════════════════════════════════════════════════════════════════

DROP POLICY IF EXISTS "unified_classes_SELECT" ON public.classes;
DROP POLICY IF EXISTS "unified_classes_INSERT" ON public.classes;
DROP POLICY IF EXISTS "unified_classes_UPDATE" ON public.classes;
DROP POLICY IF EXISTS "unified_classes_DELETE" ON public.classes;

DROP POLICY IF EXISTS classes_select ON public.classes;
DROP POLICY IF EXISTS classes_insert ON public.classes;
DROP POLICY IF EXISTS classes_update ON public.classes;
DROP POLICY IF EXISTS classes_delete ON public.classes;

-- SELECT: same school, super_admin schools, or teacher assigned to the class
CREATE POLICY classes_select ON public.classes
  FOR SELECT USING (
    -- Same school
    (school_id IN (
      SELECT p.school_id FROM public.profiles p
      WHERE p.user_id = auth.uid()
    ))
    OR
    -- super_admin's schools
    (school_id IN (
      SELECT s.school_id FROM public.schools s
      WHERE s.created_by = auth.uid()
    ))
    OR
    -- Teacher who is class_teacher, teaches a timetable slot, or is primary teacher
    (EXISTS (
      SELECT 1 FROM public.teachers t
      WHERE t.user_id = auth.uid()
        AND (
          t.teacher_id = classes.class_teacher_id
          OR EXISTS (
            SELECT 1 FROM public.timetable tt
            WHERE tt.class_id = classes.class_id AND tt.teacher_id = t.teacher_id
          )
          OR EXISTS (
            SELECT 1 FROM public.class_subjects cs
            WHERE cs.class_id = classes.class_id AND cs.primary_teacher_id = t.teacher_id
          )
        )
    ))
  );

-- INSERT: admin of same school, or super_admin
CREATE POLICY classes_insert ON public.classes
  FOR INSERT WITH CHECK (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'admin'
        AND p.school_id = classes.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = classes.school_id
    ))
  );

-- UPDATE: admin of same school, or super_admin
CREATE POLICY classes_update ON public.classes
  FOR UPDATE USING (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'admin'
        AND p.school_id = classes.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = classes.school_id
    ))
  );

-- DELETE: admin of same school, or super_admin
CREATE POLICY classes_delete ON public.classes
  FOR DELETE USING (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'admin'
        AND p.school_id = classes.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = classes.school_id
    ))
  );


-- ════════════════════════════════════════════════════════════════
-- PART 4: CLASS_SUBJECTS
-- class_subjects does not have its own school_id — access is
-- derived through the parent classes table via class_id.
-- ════════════════════════════════════════════════════════════════

DROP POLICY IF EXISTS "unified_class_subjects_SELECT" ON public.class_subjects;
DROP POLICY IF EXISTS "unified_class_subjects_INSERT" ON public.class_subjects;
DROP POLICY IF EXISTS "unified_class_subjects_UPDATE" ON public.class_subjects;
DROP POLICY IF EXISTS "unified_class_subjects_DELETE" ON public.class_subjects;

DROP POLICY IF EXISTS class_subjects_select ON public.class_subjects;
DROP POLICY IF EXISTS class_subjects_insert ON public.class_subjects;
DROP POLICY IF EXISTS class_subjects_update ON public.class_subjects;
DROP POLICY IF EXISTS class_subjects_delete ON public.class_subjects;

-- SELECT: class in user's school, super_admin's schools, or teacher's own classes
CREATE POLICY class_subjects_select ON public.class_subjects
  FOR SELECT USING (
    -- Class belongs to user's school
    (class_id IN (
      SELECT c.class_id FROM public.classes c
      WHERE c.school_id IN (
        SELECT p.school_id FROM public.profiles p
        WHERE p.user_id = auth.uid()
      )
    ))
    OR
    -- Class belongs to super_admin's schools
    (class_id IN (
      SELECT c.class_id FROM public.classes c
      WHERE c.school_id IN (
        SELECT s.school_id FROM public.schools s
        WHERE s.created_by = auth.uid()
      )
    ))
    OR
    -- Teacher who is primary teacher or class teacher for this class
    (EXISTS (
      SELECT 1 FROM public.teachers t
      WHERE t.user_id = auth.uid()
        AND (
          t.teacher_id = class_subjects.primary_teacher_id
          OR EXISTS (
            SELECT 1 FROM public.classes c
            WHERE c.class_id = class_subjects.class_id
              AND c.class_teacher_id = t.teacher_id
          )
        )
    ))
  );

-- INSERT: class in user's school or super_admin's schools
CREATE POLICY class_subjects_insert ON public.class_subjects
  FOR INSERT WITH CHECK (
    (class_id IN (
      SELECT c.class_id FROM public.classes c
      WHERE c.school_id IN (
        SELECT p.school_id FROM public.profiles p
        WHERE p.user_id = auth.uid()
      )
    ))
    OR
    (class_id IN (
      SELECT c.class_id FROM public.classes c
      WHERE c.school_id IN (
        SELECT s.school_id FROM public.schools s
        WHERE s.created_by = auth.uid()
      )
    ))
  );

-- UPDATE: class in user's school or super_admin's schools
CREATE POLICY class_subjects_update ON public.class_subjects
  FOR UPDATE USING (
    (class_id IN (
      SELECT c.class_id FROM public.classes c
      WHERE c.school_id IN (
        SELECT p.school_id FROM public.profiles p
        WHERE p.user_id = auth.uid()
      )
    ))
    OR
    (class_id IN (
      SELECT c.class_id FROM public.classes c
      WHERE c.school_id IN (
        SELECT s.school_id FROM public.schools s
        WHERE s.created_by = auth.uid()
      )
    ))
  );

-- DELETE: class in user's school or super_admin's schools
CREATE POLICY class_subjects_delete ON public.class_subjects
  FOR DELETE USING (
    (class_id IN (
      SELECT c.class_id FROM public.classes c
      WHERE c.school_id IN (
        SELECT p.school_id FROM public.profiles p
        WHERE p.user_id = auth.uid()
      )
    ))
    OR
    (class_id IN (
      SELECT c.class_id FROM public.classes c
      WHERE c.school_id IN (
        SELECT s.school_id FROM public.schools s
        WHERE s.created_by = auth.uid()
      )
    ))
  );


-- ════════════════════════════════════════════════════════════════
-- PART 5: TEACHING_PLAN_TEMPLATES
-- ════════════════════════════════════════════════════════════════

DROP POLICY IF EXISTS "unified_teaching_plan_templates_SELECT" ON public.teaching_plan_templates;
DROP POLICY IF EXISTS "unified_teaching_plan_templates_INSERT" ON public.teaching_plan_templates;
DROP POLICY IF EXISTS "unified_teaching_plan_templates_UPDATE" ON public.teaching_plan_templates;
DROP POLICY IF EXISTS "unified_teaching_plan_templates_DELETE" ON public.teaching_plan_templates;

DROP POLICY IF EXISTS teaching_plan_templates_select ON public.teaching_plan_templates;
DROP POLICY IF EXISTS teaching_plan_templates_insert ON public.teaching_plan_templates;
DROP POLICY IF EXISTS teaching_plan_templates_update ON public.teaching_plan_templates;
DROP POLICY IF EXISTS teaching_plan_templates_delete ON public.teaching_plan_templates;

-- SELECT: same school (any role), super_admin's schools
CREATE POLICY teaching_plan_templates_select ON public.teaching_plan_templates
  FOR SELECT USING (
    (school_id IN (
      SELECT p.school_id FROM public.profiles p
      WHERE p.user_id = auth.uid()
    ))
    OR
    (school_id IN (
      SELECT s.school_id FROM public.schools s
      WHERE s.created_by = auth.uid()
    ))
  );

-- INSERT: admin/teacher of same school, or super_admin
CREATE POLICY teaching_plan_templates_insert ON public.teaching_plan_templates
  FOR INSERT WITH CHECK (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name IN ('admin', 'teacher')
        AND p.school_id = teaching_plan_templates.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = teaching_plan_templates.school_id
    ))
  );

-- UPDATE: admin/teacher of same school, or super_admin
CREATE POLICY teaching_plan_templates_update ON public.teaching_plan_templates
  FOR UPDATE USING (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name IN ('admin', 'teacher')
        AND p.school_id = teaching_plan_templates.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = teaching_plan_templates.school_id
    ))
  );

-- DELETE: admin/teacher of same school, or super_admin
CREATE POLICY teaching_plan_templates_delete ON public.teaching_plan_templates
  FOR DELETE USING (
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.profiles p ON p.user_id = ur.user_id
      WHERE ur.user_id = auth.uid()
        AND rd.role_name IN ('admin', 'teacher')
        AND p.school_id = teaching_plan_templates.school_id
    ))
    OR
    (EXISTS (
      SELECT 1 FROM public.user_roles ur
      JOIN public.roles_definition rd ON rd.role_id = ur.role_id
      JOIN public.schools s ON s.created_by = auth.uid()
      WHERE ur.user_id = auth.uid()
        AND rd.role_name = 'super_admin'
        AND s.school_id = teaching_plan_templates.school_id
    ))
  );


-- ════════════════════════════════════════════════════════════════
-- VERIFICATION
-- ════════════════════════════════════════════════════════════════

DO $$
DECLARE
  v_table   TEXT;
  v_count   INTEGER;
  v_tables  TEXT[] := ARRAY['teachers', 'timetable', 'classes', 'class_subjects', 'teaching_plan_templates'];
BEGIN
  RAISE NOTICE '';
  RAISE NOTICE '===== RLS POLICY FIX VERIFICATION =====';

  FOREACH v_table IN ARRAY v_tables
  LOOP
    SELECT COUNT(*) INTO v_count
    FROM pg_policies
    WHERE schemaname = 'public' AND tablename = v_table;

    RAISE NOTICE '  % policies: % (expected 4)', v_table, v_count;
  END LOOP;

  -- Verify no stale unified_* policies remain on these tables
  SELECT COUNT(*) INTO v_count
  FROM pg_policies
  WHERE schemaname = 'public'
    AND tablename = ANY(v_tables)
    AND policyname LIKE 'unified_%';

  RAISE NOTICE '';
  IF v_count = 0 THEN
    RAISE NOTICE '✅ No stale unified_* policies remain on target tables.';
  ELSE
    RAISE WARNING '⚠ % stale unified_* policies still exist! Investigate.', v_count;
  END IF;

  RAISE NOTICE '========================================';
  RAISE NOTICE '';
END $$;

COMMIT;
