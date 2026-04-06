-- ============================================================================
-- Migration: Gap 10 — Full Fee Waiver by Principal
-- File:      20260327_002_add_invoice_waivers.sql
-- Run in:    Supabase SQL Editor
-- Safe:      Uses IF NOT EXISTS. Re-runnable.
-- ============================================================================
--
-- What this migration does
-- ------------------------
-- Creates the invoice_waivers table for emergency fee waivers.
--
-- Why NOT invoice_applied_discounts
-- -----------------------------------
-- invoice_applied_discounts.discount_id is INTEGER NOT NULL with FK to
-- discounts.id in the real DB. A waiver is structurally different:
--   - It is applied to an already-issued invoice (not at generation time)
--   - It has no corresponding Discount entity (it's a one-off admin action)
--   - It has an approver (principal approval is required)
--   - It has a mandatory reason for audit trail
-- Using a dedicated table avoids a FK violation and keeps waivers as a
-- first-class audit entity with their own query surface.
--
-- How waiver affects invoice
-- --------------------------
-- When apply_waiver() is called:
--   1. invoice.discount_total += waiver_amount
--   2. invoice.total_amount   -= waiver_amount
--   3. flush() → refresh(invoice, ["balance_due"])  (DB recomputes balance_due)
--   4. invoice.invalidate_pdf_cache()
--   5. Invoice status recomputed (waiver may make it "paid" if balance → 0)
--
-- Invariants:
--   waiver_amount > 0
--   waiver_amount <= invoice.balance_due (cannot waive more than outstanding)
--   Terminal invoices (paid/cancelled) cannot be waived (but see above —
--   a waiver might make an invoice paid, which is fine)
-- ============================================================================

BEGIN;

CREATE TABLE IF NOT EXISTS public.invoice_waivers (
    id                  BIGSERIAL        PRIMARY KEY,

    -- Tenant + invoice scope
    school_id           INTEGER          NOT NULL
                                         REFERENCES public.schools(school_id)
                                         ON DELETE CASCADE,
    invoice_id          BIGINT           NOT NULL
                                         REFERENCES public.invoices(id)
                                         ON DELETE RESTRICT,

    -- Waiver details
    waiver_amount       NUMERIC(12, 2)   NOT NULL,
    waiver_reason       TEXT             NOT NULL,

    -- Approval (principal sign-off required)
    approved_by         UUID             NULL
                                         REFERENCES public.profiles(user_id)
                                         ON DELETE SET NULL,

    -- Snapshot of invoice state at time of waiver (for audit)
    invoice_total_before    NUMERIC(12, 2) NOT NULL,
    invoice_balance_before  NUMERIC(12, 2) NOT NULL,

    -- Audit
    created_by          UUID             NULL
                                         REFERENCES public.profiles(user_id)
                                         ON DELETE SET NULL,
    created_at          TIMESTAMPTZ      NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ      NOT NULL DEFAULT NOW(),

    -- Constraints
    CONSTRAINT ck_waiver_amount_positive
        CHECK (waiver_amount > 0),
    CONSTRAINT ck_waiver_amount_lte_balance
        CHECK (waiver_amount <= invoice_balance_before + 0.01),  -- 1 paisa tolerance
    CONSTRAINT ck_waiver_reason_min_length
        CHECK (length(trim(waiver_reason)) >= 10)
);

COMMENT ON TABLE public.invoice_waivers IS
    'Emergency fee waivers applied to already-issued invoices by principal. '
    'Separate from discounts (which are applied at invoice generation time). '
    'One waiver per apply operation. Multiple waivers can be applied to one invoice.';

-- ── Indexes ────────────────────────────────────────────────────────────────

-- Waivers for a specific invoice
CREATE INDEX IF NOT EXISTS ix_invoice_waivers_invoice
    ON public.invoice_waivers (invoice_id);

-- School-level waiver report
CREATE INDEX IF NOT EXISTS ix_invoice_waivers_school
    ON public.invoice_waivers (school_id, created_at DESC);

COMMIT;