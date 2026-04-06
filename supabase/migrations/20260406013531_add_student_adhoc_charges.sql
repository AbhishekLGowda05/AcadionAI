-- ============================================================================
-- Migration: Gap 7 — Ad-Hoc Charges (Library Fine, Damage Fee, Re-test Fee)
-- File:      20260326_003_add_student_adhoc_charges.sql
-- Run in:    Supabase SQL Editor
-- Safe:      Uses IF NOT EXISTS. Re-runnable.
-- ============================================================================
--
-- What this migration does
-- ------------------------
-- Creates student_adhoc_charges table.
--
-- Purpose
-- -------
-- A student damages a lab instrument → school adds Rs500 charge to their
-- NEXT invoice. Currently the only way is creating a FeeComponent and adding
-- it to a template — which affects ALL students.
--
-- Design decisions
-- ----------------
-- 1. component_id is always NULL in invoice_items for ad-hoc charges.
--    description is the label. Prevents these from appearing in fee reports.
--
-- 2. is_billed BOOLEAN — once billed, never added again on re-generation.
--    SET atomically after the invoice line item is created.
--
-- 3. fee_term_id (nullable) — NULL means "apply to next generated invoice".
--
-- 4. invoice_id (nullable) — set when billed for traceability.
--
-- 5. is_active = FALSE for soft-delete (charge entered by mistake).
--    Finance records are never hard-deleted.
-- ============================================================================

BEGIN;

CREATE TABLE IF NOT EXISTS public.student_adhoc_charges (
    id                  BIGSERIAL        PRIMARY KEY,

    -- Tenant + student scope
    school_id           INTEGER          NOT NULL
                                         REFERENCES public.schools(school_id)
                                         ON DELETE CASCADE,
    student_id          INTEGER          NOT NULL
                                         REFERENCES public.students(student_id)
                                         ON DELETE CASCADE,
    academic_year_id    INTEGER          NOT NULL
                                         REFERENCES public.academic_years(id)
                                         ON DELETE RESTRICT,

    -- Optional: charge for a specific fee term
    -- NULL = apply to the next generated invoice regardless of term
    fee_term_id         INTEGER          NULL
                                         REFERENCES public.fee_terms(id)
                                         ON DELETE SET NULL,

    -- Charge details
    description         VARCHAR(255)     NOT NULL,
    amount              NUMERIC(12, 2)   NOT NULL,
    charge_type         VARCHAR(50)      NOT NULL DEFAULT 'other',

    -- Billing state
    is_billed           BOOLEAN          NOT NULL DEFAULT FALSE,
    invoice_id          BIGINT           NULL
                                         REFERENCES public.invoices(id)
                                         ON DELETE SET NULL,
    billed_at           TIMESTAMPTZ      NULL,

    -- Soft-delete (finance records are never hard-deleted)
    is_active           BOOLEAN          NOT NULL DEFAULT TRUE,

    -- Audit
    created_by          UUID             NULL
                                         REFERENCES public.profiles(user_id)
                                         ON DELETE SET NULL,
    created_at          TIMESTAMPTZ      NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ      NOT NULL DEFAULT NOW(),

    -- Constraints
    CONSTRAINT ck_adhoc_amount_positive
        CHECK (amount > 0),
    CONSTRAINT ck_adhoc_charge_type
        CHECK (charge_type IN (
            'library_fine',
            'lab_damage',
            'retest_fee',
            'transport_fine',
            'uniform_damage',
            'sports_damage',
            'lost_id_card',
            'other'
        ))
);

COMMENT ON TABLE public.student_adhoc_charges IS
    'Per-student one-off charges (library fines, lab damage, re-test fees). '
    'Added as invoice_items (component_id=NULL) during invoice generation. '
    'is_billed=TRUE prevents double-billing on re-generation.';

-- ── Indexes ────────────────────────────────────────────────────────────────

-- Primary billing query: "unbilled active charges for student+term"
CREATE INDEX IF NOT EXISTS ix_adhoc_charges_billing_lookup
    ON public.student_adhoc_charges
        (student_id, academic_year_id, fee_term_id)
    WHERE is_billed = FALSE AND is_active = TRUE;

-- School-level report
CREATE INDEX IF NOT EXISTS ix_adhoc_charges_school_year
    ON public.student_adhoc_charges
        (school_id, academic_year_id, created_at DESC);

-- Student-level history
CREATE INDEX IF NOT EXISTS ix_adhoc_charges_student
    ON public.student_adhoc_charges
        (student_id, school_id, created_at DESC);

COMMIT;