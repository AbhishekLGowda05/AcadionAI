-- ============================================================================
-- Migration: Gap 15 — Outstanding Balance Carry-Forward Between Academic Years
-- File:      20260329_001_add_student_balance_forward.sql
-- Run in:    Supabase SQL Editor
-- Safe:      Uses IF NOT EXISTS. Re-runnable.
-- ============================================================================
--
-- What this migration creates
-- ----------------------------
-- student_balance_forward
--   Stores outstanding balances carried from one academic year to the next.
--   Created by the year-end closing procedure.
--
-- Purpose
-- -------
-- Student in Class 5 has Rs3000 outstanding at year end (2024-25).
-- They promote to Class 6 (2025-26). When the admin generates Class 6
-- invoices, the old Rs3000 is not visible on the new year's invoices.
-- This table fixes that visibility problem.
--
-- Two modes of consumption (both optional — school decides):
--   Mode A: Visibility only — outstanding report shows carry-forward balance
--           separately. No new invoice is created.
--   Mode B: Include as line item — when generating the first invoice for
--           the new year, the carry-forward balance is added as a line item
--           (component_id=NULL, description="Balance carried forward from
--           {from_year_name}").
--
-- Immutability:
--   Once created, carry-forward records are never updated or deleted.
--   If the original invoices are subsequently paid, the carry-forward
--   remains — it is a snapshot at closing time.
--
-- One record per student per year-transition (from_year → to_year).
-- UNIQUE (school_id, student_id, from_year_id, to_year_id).
-- ============================================================================

BEGIN;

CREATE TABLE IF NOT EXISTS public.student_balance_forward (
    id                      BIGSERIAL       PRIMARY KEY,

    school_id               INTEGER         NOT NULL
                                            REFERENCES public.schools(school_id)
                                            ON DELETE CASCADE,
    student_id              INTEGER         NOT NULL
                                            REFERENCES public.students(student_id)
                                            ON DELETE CASCADE,

    -- Year the outstanding balance is FROM
    from_year_id            INTEGER         NOT NULL
                                            REFERENCES public.academic_years(id)
                                            ON DELETE RESTRICT,

    -- Year the balance is CARRIED INTO
    to_year_id              INTEGER         NOT NULL
                                            REFERENCES public.academic_years(id)
                                            ON DELETE RESTRICT,

    -- Outstanding amount at year closing
    outstanding_amount      NUMERIC(12, 2)  NOT NULL,

    -- Whether this carry-forward has been added as an invoice line item
    -- in the new year (Mode B)
    is_billed               BOOLEAN         NOT NULL DEFAULT FALSE,
    billed_invoice_id       BIGINT          NULL
                                            REFERENCES public.invoices(id)
                                            ON DELETE SET NULL,
    billed_at               TIMESTAMPTZ     NULL,

    -- Snapshot: which invoices contributed to this balance (JSON array of IDs)
    source_invoice_ids      JSONB           NOT NULL DEFAULT '[]',

    -- Audit
    created_by              UUID            NULL
                                            REFERENCES public.profiles(user_id)
                                            ON DELETE SET NULL,
    created_at              TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    -- Constraints
    CONSTRAINT uq_balance_forward_student_years
        UNIQUE (school_id, student_id, from_year_id, to_year_id),

    CONSTRAINT ck_balance_forward_positive
        CHECK (outstanding_amount > 0),

    CONSTRAINT ck_balance_forward_years_differ
        CHECK (from_year_id != to_year_id)
);

COMMENT ON TABLE public.student_balance_forward IS
    'Outstanding balances carried forward from one academic year to the next. '
    'Created by the year-end closing procedure. Immutable once created. '
    'is_billed=TRUE when the balance has been added as an invoice line item '
    'in the new year.';

-- ── Indexes ────────────────────────────────────────────────────────────────

-- Look up carry-forwards for a student in the new year
CREATE INDEX IF NOT EXISTS ix_balance_forward_student_to_year
    ON public.student_balance_forward (student_id, to_year_id)
    WHERE is_billed = FALSE;

-- School-level year-end report
CREATE INDEX IF NOT EXISTS ix_balance_forward_school_from_year
    ON public.student_balance_forward (school_id, from_year_id, created_at DESC);

-- Outstanding report: all unbilled carry-forwards for a school+year
CREATE INDEX IF NOT EXISTS ix_balance_forward_unbilled
    ON public.student_balance_forward (school_id, to_year_id)
    WHERE is_billed = FALSE;

COMMIT;