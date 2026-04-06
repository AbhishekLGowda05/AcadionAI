-- ============================================================================
-- Migration: Gap 2 — Payment Reversal / Cheque Bounce
-- File:      20260325_001_add_payment_reversal_columns.sql
-- Run in:    Supabase SQL Editor
-- Safe:      All ADD COLUMN statements use IF NOT EXISTS. Re-runnable.
-- ============================================================================
--
-- What this migration adds
-- ------------------------
-- payments table:
--   is_voided   BOOLEAN  NOT NULL DEFAULT FALSE
--   void_reason TEXT     NULL
--
-- payment_allocations table:
--   school_id        INTEGER   NULL  (FK → schools, for tenant isolation)
--   component_id     INTEGER   NULL  (FK → fee_components, for component-level tracking)
--   notes            TEXT      NULL
--   is_reversed      BOOLEAN   NOT NULL DEFAULT FALSE
--   reversed_at      TIMESTAMPTZ NULL
--   reversal_reason  TEXT      NULL
--
-- Why these columns were not in the original schema
-- --------------------------------------------------
-- The original payments table was created before the cheque bounce / reversal
-- flow was designed. The handoff document references a reverse_allocation()
-- stub that was never built. This migration completes that gap.
--
-- The payment_allocations additions (school_id, component_id, notes) were
-- referenced in the existing repositories (payment_repo.py) without hasattr
-- guards — meaning they were expected to exist but were missed in the
-- initial schema. This migration adds them.
-- ============================================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────────────────────
-- 1. payments — add voiding columns
-- ─────────────────────────────────────────────────────────────────────────────

ALTER TABLE public.payments
    ADD COLUMN IF NOT EXISTS is_voided
        BOOLEAN NOT NULL DEFAULT FALSE;

COMMENT ON COLUMN public.payments.is_voided IS
    'TRUE when this payment has been voided (e.g. cheque bounced, wrong amount entered). '
    'Voided payments are never hard-deleted. Allocations are reversed separately.';

ALTER TABLE public.payments
    ADD COLUMN IF NOT EXISTS void_reason
        TEXT NULL;

COMMENT ON COLUMN public.payments.void_reason IS
    'Mandatory when is_voided = TRUE. Describes why the payment was voided '
    '(e.g. "Cheque no. 001234 returned by bank — insufficient funds").';

-- Index: fast lookup of non-voided payments (most queries filter this way)
CREATE INDEX IF NOT EXISTS ix_payments_school_not_voided
    ON public.payments (school_id, payment_date DESC)
    WHERE is_voided = FALSE;

-- ─────────────────────────────────────────────────────────────────────────────
-- 2. payment_allocations — add school_id, component_id, notes, reversal columns
-- ─────────────────────────────────────────────────────────────────────────────

-- 2a. school_id — tenant isolation (mirrors school_id on Payment parent)
ALTER TABLE public.payment_allocations
    ADD COLUMN IF NOT EXISTS school_id
        INTEGER NULL
        REFERENCES public.schools(school_id) ON DELETE CASCADE;

COMMENT ON COLUMN public.payment_allocations.school_id IS
    'Tenant isolation key. Populated from payment.school_id on insert. '
    'NULL only for rows created before this migration.';

-- Backfill school_id from parent payment for existing rows
UPDATE public.payment_allocations pa
SET    school_id = p.school_id
FROM   public.payments p
WHERE  pa.payment_id = p.id
AND    pa.school_id IS NULL;

-- Index for school-scoped allocation queries
CREATE INDEX IF NOT EXISTS ix_payment_allocations_school
    ON public.payment_allocations (school_id);

-- 2b. component_id — optional link to the specific fee component paid
ALTER TABLE public.payment_allocations
    ADD COLUMN IF NOT EXISTS component_id
        INTEGER NULL
        REFERENCES public.fee_components(id) ON DELETE SET NULL;

COMMENT ON COLUMN public.payment_allocations.component_id IS
    'Set when partial_allocation_method = school_choice or fifo_priority. '
    'NULL = allocation not broken down by component (full payment or pro_rata).';

CREATE INDEX IF NOT EXISTS ix_payment_allocations_component
    ON public.payment_allocations (component_id)
    WHERE component_id IS NOT NULL;

-- 2c. notes — free text for allocation context
ALTER TABLE public.payment_allocations
    ADD COLUMN IF NOT EXISTS notes
        TEXT NULL;

COMMENT ON COLUMN public.payment_allocations.notes IS
    'Optional free-text context (e.g. "Applied from credit adjustment"). ';

-- 2d. is_reversed — soft reversal flag
ALTER TABLE public.payment_allocations
    ADD COLUMN IF NOT EXISTS is_reversed
        BOOLEAN NOT NULL DEFAULT FALSE;

COMMENT ON COLUMN public.payment_allocations.is_reversed IS
    'TRUE when this allocation has been reversed (payment voided / cheque bounced). '
    'Reversed allocations are never deleted — they remain as audit trail.';

-- 2e. reversed_at — when the reversal happened
ALTER TABLE public.payment_allocations
    ADD COLUMN IF NOT EXISTS reversed_at
        TIMESTAMP WITH TIME ZONE NULL;

COMMENT ON COLUMN public.payment_allocations.reversed_at IS
    'Timestamp when this allocation was reversed. NULL = never reversed.';

-- 2f. reversal_reason — why it was reversed
ALTER TABLE public.payment_allocations
    ADD COLUMN IF NOT EXISTS reversal_reason
        TEXT NULL;

COMMENT ON COLUMN public.payment_allocations.reversal_reason IS
    'Required when is_reversed = TRUE. Mirrors the parent payment.void_reason.';

-- Index: active (non-reversed) allocations per payment — most common query
CREATE INDEX IF NOT EXISTS ix_payment_allocations_not_reversed
    ON public.payment_allocations (payment_id)
    WHERE is_reversed = FALSE;

-- ─────────────────────────────────────────────────────────────────────────────
-- 3. Constraint: void_reason must be set when is_voided = TRUE
-- ─────────────────────────────────────────────────────────────────────────────
-- Uses a partial check rather than a full CHECK constraint so existing
-- non-voided rows are unaffected.

ALTER TABLE public.payments
    DROP CONSTRAINT IF EXISTS ck_payments_void_reason_required;

ALTER TABLE public.payments
    ADD CONSTRAINT ck_payments_void_reason_required
    CHECK (
        (is_voided = FALSE)
        OR
        (is_voided = TRUE AND void_reason IS NOT NULL AND length(trim(void_reason)) >= 10)
    );

COMMIT;