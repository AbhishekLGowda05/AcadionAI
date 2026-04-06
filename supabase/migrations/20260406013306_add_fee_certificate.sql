-- ============================================================================
-- Migration: Gap 3 — Fee Certificate (80C / IT Return)
-- File:      20260325_002_add_fee_certificate.sql
-- Run in:    Supabase SQL Editor
-- Safe:      All statements use IF NOT EXISTS / DO $$ guards. Re-runnable.
-- ============================================================================
--
-- What this migration does
-- ------------------------
-- 1. Adds 'fee_certificate' value to the pdf_template_type ENUM.
--    (invoice, receipt, voucher already exist — we add the fourth.)
--
-- 2. Creates fee_certificate_logs table to track every certificate issuance.
--    Provides: audit trail, serial numbering, R2 caching key.
--
-- 3. Creates a sequence for certificate serial numbers
--    (one per school per academic year, same pattern as invoice numbers).
--
-- Why fee_certificate_logs is needed
-- -----------------------------------
-- Every parent asks for an 80C / income tax fee certificate in Jan-Feb.
-- Schools that cannot produce this lose credibility.
-- The log table gives:
--   - Audit trail (who requested it, when)
--   - Sequential certificate numbers per school+year
--   - R2 cache key so regeneration is skipped if nothing changed
-- ============================================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────────────────────
-- 1. Add 'fee_certificate' to pdf_template_type ENUM
-- ─────────────────────────────────────────────────────────────────────────────
-- PostgreSQL does not support IF NOT EXISTS for ALTER TYPE ... ADD VALUE.
-- Wrap in a DO block to make it idempotent.

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1
        FROM   pg_enum e
        JOIN   pg_type t ON e.enumtypid = t.oid
        WHERE  t.typname  = 'pdf_template_type'
        AND    e.enumlabel = 'fee_certificate'
    ) THEN
        ALTER TYPE public.pdf_template_type ADD VALUE 'fee_certificate';
    END IF;
END
$$;

-- ─────────────────────────────────────────────────────────────────────────────
-- 2. Sequence for certificate numbers (per school, shared across years)
--    Certificate number format:  CERT/{year_label}/{seq:06d}
--    e.g.  CERT/2025-26/000001
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS public.fee_certificate_sequences (
    id                 SERIAL       PRIMARY KEY,
    school_id          INTEGER      NOT NULL
                                    REFERENCES public.schools(school_id)
                                    ON DELETE CASCADE,
    academic_year_id   INTEGER      NOT NULL
                                    REFERENCES public.academic_years(id)
                                    ON DELETE RESTRICT,
    last_sequence      INTEGER      NOT NULL DEFAULT 0,
    created_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_fee_cert_seq UNIQUE (school_id, academic_year_id)
);

COMMENT ON TABLE public.fee_certificate_sequences IS
    'Running counter for fee certificate numbers per school per academic year. '
    'Incremented atomically with SELECT FOR UPDATE.';

CREATE INDEX IF NOT EXISTS ix_fee_cert_seq_school_year
    ON public.fee_certificate_sequences (school_id, academic_year_id);

-- ─────────────────────────────────────────────────────────────────────────────
-- 3. fee_certificate_logs — one row per certificate issued
-- ─────────────────────────────────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS public.fee_certificate_logs (
    id                 BIGSERIAL    PRIMARY KEY,

    -- Tenant + scope
    school_id          INTEGER      NOT NULL
                                    REFERENCES public.schools(school_id)
                                    ON DELETE CASCADE,
    student_id         INTEGER      NOT NULL
                                    REFERENCES public.students(student_id)
                                    ON DELETE CASCADE,
    academic_year_id   INTEGER      NOT NULL
                                    REFERENCES public.academic_years(id)
                                    ON DELETE RESTRICT,

    -- Serial number for this certificate
    -- Format: CERT/{year_label}/{seq:06d}  e.g.  CERT/2025-26/000001
    certificate_number VARCHAR(50)  NOT NULL,

    -- Financial snapshot at time of generation (denormalised for certificate PDF)
    tuition_amount_billed   NUMERIC(12,2) NOT NULL DEFAULT 0.00,
    total_fees_billed       NUMERIC(12,2) NOT NULL DEFAULT 0.00,
    total_fees_paid         NUMERIC(12,2) NOT NULL DEFAULT 0.00,

    -- PDF caching
    -- NULL = not yet cached in R2. Set to NULL to trigger regeneration.
    r2_pdf_key         VARCHAR(500)  NULL,
    pdf_generated_at   TIMESTAMPTZ   NULL,

    -- Audit
    generated_by       UUID          NULL
                                    REFERENCES public.profiles(user_id)
                                    ON DELETE SET NULL,
    generated_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    -- Constraints
    CONSTRAINT ck_fee_cert_tuition_non_negative
        CHECK (tuition_amount_billed >= 0),
    CONSTRAINT ck_fee_cert_total_non_negative
        CHECK (total_fees_billed >= 0 AND total_fees_paid >= 0),
    CONSTRAINT ck_fee_cert_paid_lte_billed
        CHECK (total_fees_paid <= total_fees_billed + 0.01) -- 1 paisa tolerance
);

COMMENT ON TABLE public.fee_certificate_logs IS
    'Audit log and cache tracker for fee certificates (80C / IT return documents). '
    'One row per certificate generation event.';

-- ── Indexes ────────────────────────────────────────────────────────────────

-- Primary lookup: "has this student already had a certificate generated this year?"
CREATE INDEX IF NOT EXISTS ix_fee_cert_logs_student_year
    ON public.fee_certificate_logs (student_id, school_id, academic_year_id);

-- School-level listing for admin: "all certificates issued this year"
CREATE INDEX IF NOT EXISTS ix_fee_cert_logs_school_year
    ON public.fee_certificate_logs (school_id, academic_year_id, generated_at DESC);

COMMIT;