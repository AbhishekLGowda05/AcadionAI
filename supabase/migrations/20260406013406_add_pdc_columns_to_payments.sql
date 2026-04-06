-- ============================================================================
-- Migration: Gap 6 — Post-Dated Cheque (PDC) Management
-- File:      20260326_001_add_pdc_columns_to_payments.sql
-- Run in:    Supabase SQL Editor
-- Safe:      All ADD COLUMN use IF NOT EXISTS. CHECK constraint
--            is dropped-and-recreated idempotently via DO block.
-- ============================================================================
--
-- What this migration does
-- ------------------------
-- 1. Adds cheque_date           DATE NULL to payments
--    The date printed on the physical cheque (may be future-dated).
--
-- 2. Adds cheque_clearance_date DATE NULL to payments
--    The date the bank actually cleared/processed the cheque.
--    NULL = cheque has not cleared yet.
--
-- 3. Extends the payments.status CHECK constraint to include
--    'pending_clearance' alongside existing values.
--
-- Why needed
-- ----------
-- Schools accept PDCs (Post-Dated Cheques) routinely.
-- A parent submits 4 cheques for April/July/October/January.
-- Recording them as "completed" immediately is WRONG —
-- the money has not arrived yet. This breaks cash book accuracy.
--
-- PDC flow:
--   record_pdc()  → status='pending_clearance', cheque_date set
--                   invoice.amount_paid NOT updated yet
--   clear_pdc()   → status='completed', cheque_clearance_date set
--                   invoice.amount_paid updated (normal allocation flow)
--   bounce        → reverse_payment() (Gap 2) handles this
-- ============================================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────────────────────
-- 1. Add cheque_date
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE public.payments
    ADD COLUMN IF NOT EXISTS cheque_date
        DATE NULL;

COMMENT ON COLUMN public.payments.cheque_date IS
    'Date printed on the post-dated cheque. May be a future date. '
    'NULL for non-cheque payments.';

-- ─────────────────────────────────────────────────────────────────────────────
-- 2. Add cheque_clearance_date
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE public.payments
    ADD COLUMN IF NOT EXISTS cheque_clearance_date
        DATE NULL;

COMMENT ON COLUMN public.payments.cheque_clearance_date IS
    'Date the cheque was actually cleared by the bank. '
    'NULL = not yet cleared. Set by clear_pdc() when bank confirms.';

-- ─────────────────────────────────────────────────────────────────────────────
-- 3. Extend status CHECK constraint to allow 'pending_clearance'
--
--    PostgreSQL does not support ALTER TABLE ... MODIFY CHECK.
--    Must drop and recreate. Wrapped in DO block for idempotency.
-- ─────────────────────────────────────────────────────────────────────────────
DO $$
DECLARE
    constraint_exists BOOLEAN;
BEGIN
    -- Check if the OLD constraint (without pending_clearance) exists
    SELECT EXISTS (
        SELECT 1
        FROM   information_schema.check_constraints
        WHERE  constraint_schema = 'public'
          AND  constraint_name   = 'payments_status_check'
    ) INTO constraint_exists;

    IF constraint_exists THEN
        ALTER TABLE public.payments
            DROP CONSTRAINT payments_status_check;
    END IF;

    -- Recreate with pending_clearance included
    -- Uses IF NOT EXISTS pattern via naming — safe to re-run
    ALTER TABLE public.payments
        ADD CONSTRAINT payments_status_check
        CHECK (status IN (
            'pending',
            'pending_clearance',
            'completed',
            'failed',
            'refunded'
        ));
END
$$;

-- ─────────────────────────────────────────────────────────────────────────────
-- 4. Indexes
-- ─────────────────────────────────────────────────────────────────────────────

-- Fast lookup: "all PDCs pending clearance for this school"
CREATE INDEX IF NOT EXISTS ix_payments_pending_clearance
    ON public.payments (school_id, cheque_date ASC)
    WHERE status = 'pending_clearance';

-- Fast lookup: "PDCs whose cheque_date is today" (nightly alert job)
CREATE INDEX IF NOT EXISTS ix_payments_cheque_date
    ON public.payments (cheque_date)
    WHERE cheque_date IS NOT NULL
      AND status = 'pending_clearance';

COMMIT;