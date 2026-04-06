-- ============================================================================
-- Migration: Gap 20 — School Tax Settings & Financial Year
-- File:      20260330_003_add_financial_year_settings.sql
-- Run in:    Supabase SQL Editor
-- Safe:      ADD COLUMN IF NOT EXISTS. Re-runnable.
-- ============================================================================
--
-- Indian financial year is April–March (month 4).
-- Some schools (international boards, trusts) may use a different
-- financial year start. This affects:
--   1. Tally export: which "financial year" a transaction belongs to
--   2. Reports: optional financial_year filter separate from academic_year
--   3. GST compliance: tax periods align with financial year
--
-- Implementation:
--   Add financial_year_start_month to schools table.
--   Default 4 = April (Indian standard).
--   TallyExportService uses this when splitting transactions by
--   financial year in xlsx (one tab per financial year).
--
-- Also adds gst_registered and gst_registered_name for schools
-- that are registered under GST for hostel/transport fees.
-- ============================================================================

BEGIN;

-- Financial year start month (1-12, default 4 = April)
ALTER TABLE public.schools
    ADD COLUMN IF NOT EXISTS financial_year_start_month
        SMALLINT NOT NULL DEFAULT 4;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_financial_year_month'
    ) THEN
        ALTER TABLE public.schools
        ADD CONSTRAINT ck_financial_year_month
        CHECK (financial_year_start_month BETWEEN 1 AND 12);
    END IF;
END;
$$;

COMMENT ON COLUMN public.schools.financial_year_start_month IS
    'Month (1-12) when the financial year starts. Default 4 = April. '
    'Used for Tally export splitting and GST period alignment.';

-- GST registration status (stored in configuration JSONB already,
-- but adding a dedicated column for indexed queries)
ALTER TABLE public.schools
    ADD COLUMN IF NOT EXISTS gst_registered
        BOOLEAN NOT NULL DEFAULT FALSE;

ALTER TABLE public.schools
    ADD COLUMN IF NOT EXISTS gst_registered_name
        VARCHAR(100) NULL;

COMMENT ON COLUMN public.schools.gst_registered IS
    'TRUE if school is registered under GST (typically for hostel/transport).';
COMMENT ON COLUMN public.schools.gst_registered_name IS
    'GST-registered business name (may differ from school display name).';

COMMIT;