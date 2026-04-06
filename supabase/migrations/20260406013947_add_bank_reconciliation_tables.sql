-- ============================================================================
-- Migration: Gap 17 — Bulk Bank Reconciliation (NEFT Import)
-- File:      20260329_002_add_bank_reconciliation_tables.sql
-- Run in:    Supabase SQL Editor
-- Safe:      Uses IF NOT EXISTS. Re-runnable.
-- ============================================================================
--
-- Two tables:
--
-- 1. bank_reconciliation_uploads
--    One row per CSV/JSON batch uploaded by the accountant.
--    Tracks the upload source, date range, and processing status.
--
-- 2. bank_credit_entries
--    One row per bank credit line from the uploaded statement.
--    Can be: auto-matched → student+invoice identified automatically
--            pending       → waiting for manual match
--            matched       → manually matched by accountant
--            ignored       → duplicate / already recorded
--
-- Auto-match logic (BankReconciliationService):
--    For each credit entry:
--      1. Try to match by reference_number (UTR) → payments.reference_number
--      2. If no UTR match: fuzzy match by amount + depositor_name similarity
--         against students table (60% name similarity threshold)
--      3. Auto-matched entries → suggest_student_id + suggest_invoice_id set
--      4. Accountant confirms: POST /payments/reconcile-match {entry_id, student_id, invoice_id}
--         → creates a Payment record and allocation
-- ============================================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────────────────────
-- 1. bank_reconciliation_uploads
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.bank_reconciliation_uploads (
    id              BIGSERIAL       PRIMARY KEY,
    school_id       INTEGER         NOT NULL
                                    REFERENCES public.schools(school_id)
                                    ON DELETE CASCADE,

    academic_year_id INTEGER        NOT NULL
                                    REFERENCES public.academic_years(id)
                                    ON DELETE RESTRICT,

    -- Upload metadata
    uploaded_by     UUID            NULL
                                    REFERENCES public.profiles(user_id)
                                    ON DELETE SET NULL,
    filename        VARCHAR(255)    NULL,
    source_format   VARCHAR(20)     NOT NULL DEFAULT 'csv',

    -- Stats (populated after processing)
    total_entries   INTEGER         NOT NULL DEFAULT 0,
    auto_matched    INTEGER         NOT NULL DEFAULT 0,
    pending_review  INTEGER         NOT NULL DEFAULT 0,
    ignored         INTEGER         NOT NULL DEFAULT 0,
    total_amount    NUMERIC(12, 2)  NOT NULL DEFAULT 0,

    status          VARCHAR(20)     NOT NULL DEFAULT 'processing',

    created_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    CONSTRAINT ck_recon_upload_format
        CHECK (source_format IN ('csv', 'json', 'xlsx')),
    CONSTRAINT ck_recon_upload_status
        CHECK (status IN ('processing', 'completed', 'failed'))
);

-- ─────────────────────────────────────────────────────────────────────────────
-- 2. bank_credit_entries
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.bank_credit_entries (
    id              BIGSERIAL       PRIMARY KEY,
    school_id       INTEGER         NOT NULL
                                    REFERENCES public.schools(school_id)
                                    ON DELETE CASCADE,
    upload_id       BIGINT          NOT NULL
                                    REFERENCES public.bank_reconciliation_uploads(id)
                                    ON DELETE CASCADE,

    -- Bank statement fields
    transaction_date DATE           NOT NULL,
    amount          NUMERIC(12, 2)  NOT NULL,
    reference_number VARCHAR(100)   NULL,    -- UTR number
    depositor_name  VARCHAR(200)    NULL,
    narration       TEXT            NULL,

    -- Match result
    match_status    VARCHAR(20)     NOT NULL DEFAULT 'pending',

    -- Auto-match suggestions (set by service, confirmed by accountant)
    suggest_student_id  INTEGER     NULL
                                    REFERENCES public.students(student_id)
                                    ON DELETE SET NULL,
    suggest_invoice_id  BIGINT      NULL
                                    REFERENCES public.invoices(id)
                                    ON DELETE SET NULL,
    match_confidence    SMALLINT    NULL,    -- 0-100 confidence score

    -- Confirmed match (set when accountant confirms)
    matched_student_id  INTEGER     NULL
                                    REFERENCES public.students(student_id)
                                    ON DELETE SET NULL,
    matched_invoice_id  BIGINT      NULL
                                    REFERENCES public.invoices(id)
                                    ON DELETE SET NULL,
    matched_payment_id  BIGINT      NULL
                                    REFERENCES public.payments(id)
                                    ON DELETE SET NULL,
    matched_by          UUID        NULL
                                    REFERENCES public.profiles(user_id)
                                    ON DELETE SET NULL,
    matched_at          TIMESTAMPTZ NULL,

    -- Ignore reason (for duplicates)
    ignore_reason   VARCHAR(200)    NULL,

    created_at      TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    CONSTRAINT ck_bank_entry_status
        CHECK (match_status IN ('pending', 'auto_matched', 'matched', 'ignored')),
    CONSTRAINT ck_bank_entry_amount
        CHECK (amount > 0),
    CONSTRAINT ck_bank_confidence
        CHECK (match_confidence IS NULL OR
               (match_confidence >= 0 AND match_confidence <= 100))
);

COMMENT ON TABLE public.bank_credit_entries IS
    'Individual bank credit lines from NEFT/RTGS statement imports. '
    'auto_matched = service found a likely student+invoice match. '
    'matched = accountant confirmed the match and payment was recorded. '
    'ignored = duplicate or already reconciled.';

-- ── Indexes ────────────────────────────────────────────────────────────────

CREATE INDEX IF NOT EXISTS ix_bank_entries_upload
    ON public.bank_credit_entries (upload_id, match_status);

CREATE INDEX IF NOT EXISTS ix_bank_entries_school_date
    ON public.bank_credit_entries (school_id, transaction_date DESC);

CREATE INDEX IF NOT EXISTS ix_bank_entries_pending
    ON public.bank_credit_entries (school_id)
    WHERE match_status IN ('pending', 'auto_matched');

-- Match by UTR (reference_number)
CREATE INDEX IF NOT EXISTS ix_bank_entries_reference
    ON public.bank_credit_entries (reference_number)
    WHERE reference_number IS NOT NULL;

COMMIT;