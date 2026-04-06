-- ============================================================================
-- Migration: Gap 9 — Receipt Cancellation
-- File:      20260327_001_add_void_type_to_payments.sql
-- Run in:    Supabase SQL Editor
-- Safe:      ADD COLUMN IF NOT EXISTS. Re-runnable.
-- ============================================================================
--
-- What this migration does
-- ------------------------
-- Adds void_type VARCHAR(20) to payments with a CHECK constraint.
--
-- Why needed
-- ----------
-- Gap 2 added is_voided + void_reason but cannot distinguish between:
--
--   'reversal'     — cheque bounced / payment bounced after bank clearance
--   'cancellation' — wrong amount entered by accountant (wrong receipt)
--
-- This distinction matters in three places:
--   1. Receipt book report: shows "CANCELLED" watermark for cancellations
--      (sequential integrity is maintained — receipt number is not reused)
--   2. Cash book: cancelled receipts are excluded from daily totals
--   3. Audit trail: different void types signal different root causes
--
-- Cancelled receipts:
--   - Retain their receipt_number (no gap-filling, no reuse)
--   - appear in receipt book with void_type='cancellation' for the watermark
--   - are NOT counted in daily cash totals (is_voided=TRUE already handles this)
-- ============================================================================

BEGIN;

ALTER TABLE public.payments
    ADD COLUMN IF NOT EXISTS void_type
        VARCHAR(20) NULL;

COMMENT ON COLUMN public.payments.void_type IS
    'NULL = not voided. '
    '''cancellation'' = wrong amount entered (receipt cancellation). '
    '''reversal'' = cheque bounced or bank reversal. '
    'Set at the same time as is_voided = TRUE.';

-- Constraint: when set, must be a known type
ALTER TABLE public.payments
    DROP CONSTRAINT IF EXISTS ck_payments_void_type;

ALTER TABLE public.payments
    ADD CONSTRAINT ck_payments_void_type
    CHECK (
        void_type IS NULL
        OR void_type IN ('cancellation', 'reversal')
    );

-- Constraint: void_type must be set when is_voided = TRUE
-- (only if is_voided exists — it was added in Gap 2 migration)
ALTER TABLE public.payments
    DROP CONSTRAINT IF EXISTS ck_payments_void_type_required_when_voided;

ALTER TABLE public.payments
    ADD CONSTRAINT ck_payments_void_type_required_when_voided
    CHECK (
        (is_voided = FALSE)
        OR (is_voided = TRUE AND void_type IS NOT NULL)
    );

-- Backfill: any existing voided payments (from Gap 2 testing) get 'reversal'
UPDATE public.payments
SET    void_type = 'reversal'
WHERE  is_voided = TRUE
  AND  void_type IS NULL;

-- Index for receipt book report queries: cancelled receipts per school+year
CREATE INDEX IF NOT EXISTS ix_payments_cancellations
    ON public.payments (school_id, payment_date DESC)
    WHERE void_type = 'cancellation';

COMMIT;