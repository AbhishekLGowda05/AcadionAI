-- Migration: Fix record_class_history trigger to use COALESCE fallback
--
-- BUG #3 defence-in-depth:
--   The trigger looks up school_id from profiles.user_id.
--   If profiles.school_id is NULL, the academic_year lookup
--   returns NULL → NOT NULL constraint violation on class_history.
--
-- FIX:
--   Use COALESCE to fall back to the Postgres session variable
--   app.current_school_id, which the application layer sets via
--   SET LOCAL before updating students.current_class_id.

BEGIN;

CREATE OR REPLACE FUNCTION "public"."record_class_history"() RETURNS "trigger"
    LANGUAGE "plpgsql" SECURITY DEFINER
    SET "search_path" TO 'public', 'auth'
    AS $$
DECLARE
    v_school_id INTEGER;
    v_academic_year_id INTEGER;
BEGIN
    -- Get school_id from profile, falling back to session variable
    -- set by the application layer (SET LOCAL app.current_school_id).
    v_school_id := COALESCE(
        (SELECT p.school_id FROM public.profiles p WHERE p.user_id = NEW.user_id),
        current_setting('app.current_school_id', true)::integer
    );

    -- If we still have no school_id, we cannot proceed safely.
    IF v_school_id IS NULL THEN
        RAISE WARNING 'record_class_history: no school_id for user_id=%, skipping', NEW.user_id;
        RETURN NEW;
    END IF;

    -- Get active academic year for this school
    SELECT id INTO v_academic_year_id
    FROM public.academic_years
    WHERE school_id = v_school_id
    AND is_active = TRUE
    LIMIT 1;

    -- If no active academic year exists, skip rather than crash
    IF v_academic_year_id IS NULL THEN
        RAISE WARNING 'record_class_history: no active academic year for school_id=%, skipping', v_school_id;
        RETURN NEW;
    END IF;

    -- Mark previous history as not current
    UPDATE public.class_history
    SET is_current = FALSE
    WHERE student_id = NEW.student_id
    AND is_current = TRUE;

    -- Insert new history record
    IF NEW.current_class_id IS NOT NULL THEN
        INSERT INTO public.class_history (
            student_id,
            class_id,
            academic_year_id,
            school_id,
            moved_from_class_id,
            created_by
        ) VALUES (
            NEW.student_id,
            NEW.current_class_id,
            v_academic_year_id,
            v_school_id,
            OLD.current_class_id,
            auth.uid()
        );
    END IF;

    RETURN NEW;
END;
$$;

-- Ownership stays with postgres (matches original)
ALTER FUNCTION "public"."record_class_history"() OWNER TO "postgres";

-- VERIFICATION
DO $$
DECLARE
  v_has_coalesce BOOLEAN;
BEGIN
  SELECT prosrc LIKE '%COALESCE%' AND prosrc LIKE '%app.current_school_id%'
  INTO v_has_coalesce
  FROM pg_proc WHERE proname = 'record_class_history';

  RAISE NOTICE '===== VERIFY: 20260228120000_fix_class_history_trigger_school_id_fallback.sql =====';
  RAISE NOTICE 'record_class_history has COALESCE fallback: % (expected true)', v_has_coalesce;
  RAISE NOTICE 'Verification complete.';
END $$;

COMMIT;
