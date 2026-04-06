-- ============================================================================
-- Migration: Gap 19 — Third-Party Scholarship Payments
-- File:      20260330_002_add_payment_payer_columns.sql
-- Run in:    Supabase SQL Editor
-- Safe:      ADD COLUMN IF NOT EXISTS. Re-runnable.
-- ============================================================================
--
-- Adds payer_type, payer_name, and payer_reference to payments.
--
-- Use case:
--   Government scholarship pays student fees directly.
--   School needs to record the payment with the scholarship as payer,
--   not the parent — for proper Tally export and financial reporting.
--
-- payer_type:
--   'parent'      — default, normal case
--   'scholarship' — government/trust scholarship
--   'employer'    — parent's employer pays fees
--   'government'  — direct government payment
--   'other'       — any other third-party payer
--
-- payer_name: name of scholarship/employer (e.g. "PM Vidyalakshmi Scholarship")
-- payer_reference: sanction order number, scholarship ID, etc.
--
-- These flow through to:
--   1. Reports: separate scholarship payment rows vs parent payments
--   2. Tally export: different Tally ledger may apply for scholarships
--   3. Fee certificate (80C): parent portion vs scholarship portion
-- ============================================================================

BEGIN;

ALTER TABLE public.payments
    ADD COLUMN IF NOT EXISTS payer_type VARCHAR(20) NOT NULL DEFAULT 'parent';

ALTER TABLE public.payments
    ADD COLUMN IF NOT EXISTS payer_name VARCHAR(200) NULL;

ALTER TABLE public.payments
    ADD COLUMN IF NOT EXISTS payer_reference VARCHAR(200) NULL;

-- Add check constraint for valid payer_type values
-- (only if constraint doesn't already exist)
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'ck_payment_payer_type'
    ) THEN
        ALTER TABLE public.payments
        ADD CONSTRAINT ck_payment_payer_type
        CHECK (payer_type IN ('parent', 'scholarship', 'employer', 'government', 'other'));
    END IF;
END;
$$;

COMMENT ON COLUMN public.payments.payer_type IS
    'Who made the payment: parent (default), scholarship, employer, government, other.';
COMMENT ON COLUMN public.payments.payer_name IS
    'Name of the payer (e.g. PM Vidyalakshmi Scholarship, IBM Employee Trust).';
COMMENT ON COLUMN public.payments.payer_reference IS
    'Scholarship sanction order number or employer reference.';

-- Index for scholarship payment reports
CREATE INDEX IF NOT EXISTS ix_payments_payer_type
    ON public.payments (school_id, payer_type)
    WHERE payer_type != 'parent';

COMMIT;