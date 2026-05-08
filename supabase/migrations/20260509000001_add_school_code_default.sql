-- =============================================================================
-- Migration: 20260509000001_add_school_code_default.sql
-- Purpose:   Harden schools.school_code against seed/insert failures.
--
-- PROBLEM:
--   Migration 20260315100000 added school_code VARCHAR(10) NOT NULL with a
--   backfill for rows that existed at migration time.  Any INSERT that runs
--   AFTER that migration and omits school_code (e.g. seed.sql, onboarding
--   flows, tests) fails with:
--     null value in column "school_code" … violates not-null constraint
--
-- FIXES:
--   1. Add a DEFAULT expression so INSERT without school_code never fails.
--   2. Backfill the two foundation schools with stable, readable codes.
--   3. Backfill any other NULL/empty rows defensively (idempotent).
--
-- SAFE TO RE-RUN: Yes — all operations are guarded with IF/WHERE checks.
-- TRANSACTION:    Yes
-- =============================================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────────────────────
-- 1. Add DEFAULT so omitted school_code is auto-generated, not NULL
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE public.schools
    ALTER COLUMN school_code
        SET DEFAULT ('SCH_' || UPPER(SUBSTR(MD5(GEN_RANDOM_UUID()::TEXT), 1, 6)));

-- ─────────────────────────────────────────────────────────────────────────────
-- 2. Set stable readable codes for the two foundation schools.
--    These are dev/test fixtures with fixed IDs — codes are authoritative.
--    The auto-backfill in 20260315100000 derives short codes ('AI', 'SA');
--    override them here with descriptive codes.
-- ─────────────────────────────────────────────────────────────────────────────
UPDATE public.schools SET school_code = 'ACADIO' WHERE school_id = 1;
UPDATE public.schools SET school_code = 'SPRFLD' WHERE school_id = 2;

-- ─────────────────────────────────────────────────────────────────────────────
-- 3. Defensive backfill for any other rows where school_code is NULL or blank
--    (handles edge cases from other onboarding paths)
-- ─────────────────────────────────────────────────────────────────────────────
UPDATE public.schools
SET school_code = 'SCH_' || UPPER(SUBSTR(MD5(school_id::TEXT), 1, 6))
WHERE school_code IS NULL OR TRIM(school_code) = '';

-- ─────────────────────────────────────────────────────────────────────────────
-- VERIFICATION
-- ─────────────────────────────────────────────────────────────────────────────
DO $$
DECLARE
    v_has_default   BOOLEAN;
    v_null_codes    INTEGER;
    v_school1_code  TEXT;
    v_school2_code  TEXT;
BEGIN
    SELECT column_default IS NOT NULL
    INTO   v_has_default
    FROM   information_schema.columns
    WHERE  table_schema = 'public'
      AND  table_name   = 'schools'
      AND  column_name  = 'school_code';

    SELECT COUNT(*)
    INTO   v_null_codes
    FROM   public.schools
    WHERE  school_code IS NULL OR TRIM(school_code) = '';

    SELECT school_code INTO v_school1_code FROM public.schools WHERE school_id = 1;
    SELECT school_code INTO v_school2_code FROM public.schools WHERE school_id = 2;

    RAISE NOTICE '=== 20260509000001 VERIFY ===';
    RAISE NOTICE 'schools.school_code has DEFAULT : % (expected true)',  v_has_default;
    RAISE NOTICE 'rows with NULL/blank school_code: % (expected 0)',     v_null_codes;
    RAISE NOTICE 'school_id=1 school_code         : % (expected ACADIO)',v_school1_code;
    RAISE NOTICE 'school_id=2 school_code         : % (expected SPRFLD)',v_school2_code;
    RAISE NOTICE '=============================';

    IF v_null_codes > 0 THEN
        RAISE EXCEPTION 'school_code backfill incomplete: % rows still null/blank', v_null_codes;
    END IF;
END $$;

COMMIT;
