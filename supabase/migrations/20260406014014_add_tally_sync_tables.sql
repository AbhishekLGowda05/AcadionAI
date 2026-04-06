-- ============================================================================
-- Migration: Gap 18 — Tally Sync Status Tracking
-- File:      20260330_001_add_tally_sync_tables.sql
-- Run in:    Supabase SQL Editor
-- Safe:      Uses IF NOT EXISTS / ADD COLUMN IF NOT EXISTS. Re-runnable.
-- ============================================================================
--
-- What this migration does
-- -------------------------
-- 1. Creates tally_sync_batches table
--    Tracks every Tally export: who exported, date range, row count, batch ID.
--    Each Payment and ExpenseVoucher can reference the batch that included them.
--
-- 2. Adds tally_sync_batch_id to payments
--    NULL  = never exported to Tally
--    set   = exported in this batch
--
-- 3. Adds tally_sync_batch_id to expense_vouchers
--    Same semantics as payments.
--
-- Design notes:
--    tally_only_new=True in GET /reports/tally-export means:
--    WHERE payments.tally_sync_batch_id IS NULL
--
--    A batch is created atomically before UPDATE of the FK columns,
--    so partial failures leave rows with NULL (unexported) rather than
--    pointing to a non-existent batch.
-- ============================================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────────────────────
-- 1. tally_sync_batches
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.tally_sync_batches (
    id              BIGSERIAL       PRIMARY KEY,

    school_id       INTEGER         NOT NULL
                                    REFERENCES public.schools(school_id)
                                    ON DELETE CASCADE,
    academic_year_id INTEGER        NOT NULL
                                    REFERENCES public.academic_years(id)
                                    ON DELETE RESTRICT,

    -- Date range of transactions included
    export_from     DATE            NOT NULL,
    export_to       DATE            NOT NULL,

    -- Stats (populated after export completes)
    payment_count   INTEGER         NOT NULL DEFAULT 0,
    voucher_count   INTEGER         NOT NULL DEFAULT 0,
    total_rows      INTEGER         NOT NULL DEFAULT 0,

    -- Export format used
    export_format   VARCHAR(10)     NOT NULL DEFAULT 'xlsx',

    -- Audit
    exported_by     UUID            NULL
                                    REFERENCES public.profiles(user_id)
                                    ON DELETE SET NULL,
    exported_at     TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    -- R2 key for the generated file (so admin can re-download)
    r2_file_key     VARCHAR(500)    NULL,

    CONSTRAINT ck_tally_batch_format
        CHECK (export_format IN ('xlsx', 'csv', 'json')),
    CONSTRAINT ck_tally_batch_date_order
        CHECK (export_from <= export_to)
);

COMMENT ON TABLE public.tally_sync_batches IS
    'Records each Tally export batch. '
    'payments.tally_sync_batch_id and expense_vouchers.tally_sync_batch_id '
    'point to the batch that included them. NULL = never exported.';

-- ─────────────────────────────────────────────────────────────────────────────
-- 2. Add tally_sync_batch_id to payments
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE public.payments
    ADD COLUMN IF NOT EXISTS tally_sync_batch_id BIGINT
        NULL
        REFERENCES public.tally_sync_batches(id)
        ON DELETE SET NULL;

COMMENT ON COLUMN public.payments.tally_sync_batch_id IS
    'NULL = never exported to Tally. Set after batch is marked synced.';

-- ─────────────────────────────────────────────────────────────────────────────
-- 3. Add tally_sync_batch_id to expense_vouchers
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE public.expense_vouchers
    ADD COLUMN IF NOT EXISTS tally_sync_batch_id BIGINT
        NULL
        REFERENCES public.tally_sync_batches(id)
        ON DELETE SET NULL;

COMMENT ON COLUMN public.expense_vouchers.tally_sync_batch_id IS
    'NULL = never exported to Tally. Set after batch is marked synced.';

-- ── Indexes ────────────────────────────────────────────────────────────────

-- Batch lookup per school
CREATE INDEX IF NOT EXISTS ix_tally_batches_school
    ON public.tally_sync_batches (school_id, exported_at DESC);

-- tally_only_new filter: find unsynced payments for a school
CREATE INDEX IF NOT EXISTS ix_payments_tally_sync
    ON public.payments (school_id)
    WHERE tally_sync_batch_id IS NULL AND is_voided = FALSE;

-- tally_only_new filter: find unsynced vouchers
CREATE INDEX IF NOT EXISTS ix_vouchers_tally_sync
    ON public.expense_vouchers (school_id)
    WHERE tally_sync_batch_id IS NULL;

COMMIT;