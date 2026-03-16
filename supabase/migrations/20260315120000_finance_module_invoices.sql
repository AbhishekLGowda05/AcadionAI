-- ============================================================
-- Migration: Finance Module — Invoice Enhancements (v2 FIXED)
-- File:      20260315120000_finance_module_invoices.sql
-- Created:   2026-03-15
-- Fixed:     2026-03-16
--
-- FIX: ERROR 42804 — "default for column status cannot be cast
--      automatically to type invoice_status_type"
--
-- ROOT CAUSE: PostgreSQL cannot simultaneously change a column's
-- type AND cast its existing default in one ALTER COLUMN statement.
-- The old default 'draft'::character varying cannot be auto-cast
-- to the ENUM invoice_status_type.
--
-- SOLUTION: Three separate ALTER COLUMN statements in this order:
--   1. DROP DEFAULT first (removes the VARCHAR default)
--   2. ALTER COLUMN TYPE with USING clause (casts existing data)
--   3. SET DEFAULT using ENUM literal (sets new ENUM default)
--
-- DEPENDS ON: 20260315090000, 20260315100000, 20260315110000
-- SAFE TO RE-RUN: Yes — all DDL uses IF NOT EXISTS / IF EXISTS guards
-- TRANSACTION:    Yes
-- ============================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────
-- STEP 1: Migrate invoices.status VARCHAR → ENUM
--
-- Must be done in exactly 3 separate ALTER COLUMN statements.
-- Doing this in one statement causes ERROR 42804 because PostgreSQL
-- tries to apply the old VARCHAR default 'draft' to the ENUM type
-- simultaneously, which it cannot do automatically.
-- ─────────────────────────────────────────────────────────────

-- 1a. Drop the old CHECK constraint
ALTER TABLE public.invoices
    DROP CONSTRAINT IF EXISTS invoices_status_check;

-- 1b. Drop the existing VARCHAR default FIRST
--     (cannot cast while a default of the wrong type exists)
ALTER TABLE public.invoices
    ALTER COLUMN status DROP DEFAULT;

-- 1c. Change the column type to ENUM with explicit USING cast
--     USING clause tells Postgres exactly how to convert existing data
ALTER TABLE public.invoices
    ALTER COLUMN status TYPE public.invoice_status_type
    USING status::text::public.invoice_status_type;

-- 1d. Re-apply the default using the ENUM type
ALTER TABLE public.invoices
    ALTER COLUMN status SET DEFAULT 'draft'::public.invoice_status_type;

-- ─────────────────────────────────────────────────────────────
-- STEP 2: Add new columns to invoices
-- ─────────────────────────────────────────────────────────────
ALTER TABLE public.invoices
    ADD COLUMN IF NOT EXISTS fee_term_id      INTEGER      DEFAULT NULL
                             REFERENCES public.fee_terms(id) ON DELETE RESTRICT,
    ADD COLUMN IF NOT EXISTS idempotency_key  VARCHAR(100) DEFAULT NULL,
    ADD COLUMN IF NOT EXISTS generated_by     UUID         DEFAULT NULL
                             REFERENCES public.profiles(user_id),
    -- Snapshot of student segment at generation time (boys/girls/all etc.)
    -- Stored as text so it remains readable even if ENUM values change later
    ADD COLUMN IF NOT EXISTS segment          VARCHAR(20)  DEFAULT NULL,
    ADD COLUMN IF NOT EXISTS pdf_r2_key       VARCHAR(500) DEFAULT NULL,
    ADD COLUMN IF NOT EXISTS pdf_generated_at TIMESTAMPTZ  DEFAULT NULL;

-- Idempotency key unique index (partial — only non-null values)
CREATE UNIQUE INDEX IF NOT EXISTS uq_invoice_idempotency_key
    ON public.invoices (idempotency_key)
    WHERE idempotency_key IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_invoices_fee_term
    ON public.invoices (school_id, fee_term_id) WHERE fee_term_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_invoices_pdf_r2_key
    ON public.invoices (pdf_r2_key) WHERE pdf_r2_key IS NOT NULL;

COMMENT ON COLUMN public.invoices.idempotency_key IS
'Format: {school_id}:{student_id}:{fee_term_id}. DB-level guard against duplicate invoice generation.
INSERT ... ON CONFLICT (idempotency_key) DO NOTHING on bulk generation.';

COMMENT ON COLUMN public.invoices.segment IS
'Snapshot of student segment (boys/girls/all/hosteller/day_scholar) at generation time.
Preserved so we know which template was applied even if student data changes later.';

COMMENT ON COLUMN public.invoices.pdf_r2_key IS
'R2 object key: invoices/{school_id}/{year_label}/{term_id}/{invoice_number}.pdf
NULL = not yet generated. Set to NULL to invalidate cache (triggers regeneration on next download).';

-- ─────────────────────────────────────────────────────────────
-- STEP 3: Extend invoice_items with full GST breakdown columns
-- ─────────────────────────────────────────────────────────────
ALTER TABLE public.invoice_items
    ADD COLUMN IF NOT EXISTS base_amount     NUMERIC(12,2) NOT NULL DEFAULT 0.00,
    ADD COLUMN IF NOT EXISTS gst_rate        NUMERIC(5,2)  NOT NULL DEFAULT 0.00,
    ADD COLUMN IF NOT EXISTS gst_amount      NUMERIC(12,2) NOT NULL DEFAULT 0.00,
    ADD COLUMN IF NOT EXISTS total_amount    NUMERIC(12,2) NOT NULL DEFAULT 0.00,
    ADD COLUMN IF NOT EXISTS discount_amount NUMERIC(12,2) NOT NULL DEFAULT 0.00,
    ADD COLUMN IF NOT EXISTS net_amount      NUMERIC(12,2) NOT NULL DEFAULT 0.00;

-- Back-fill existing rows: treat old amount as base = total = net
-- (pre-migration rows had no GST breakdown)
UPDATE public.invoice_items
SET
    base_amount     = amount,
    gst_rate        = 0.00,
    gst_amount      = 0.00,
    total_amount    = amount,
    discount_amount = 0.00,
    net_amount      = amount
WHERE base_amount = 0.00 AND amount > 0;

COMMENT ON COLUMN public.invoice_items.base_amount IS
'Pre-GST amount for this line. base_amount + gst_amount = total_amount.';
COMMENT ON COLUMN public.invoice_items.gst_rate IS
'GST percentage applied to this line. Snapshot from fee_components.gst_rate at generation time.';
COMMENT ON COLUMN public.invoice_items.gst_amount IS
'GST rupee amount. For non-inclusive: base_amount * gst_rate / 100.';
COMMENT ON COLUMN public.invoice_items.total_amount IS
'base_amount + gst_amount. Pre-discount gross for this line.';
COMMENT ON COLUMN public.invoice_items.discount_amount IS
'Rupee discount applied to this component line specifically.';
COMMENT ON COLUMN public.invoice_items.net_amount IS
'Final amount for this line: total_amount - discount_amount. What appears on the invoice.';

-- ─────────────────────────────────────────────────────────────
-- STEP 4: receipt_book_sequences
-- Running serial numbers for cash/offline receipts per school per year
-- ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.receipt_book_sequences (
    id               SERIAL       PRIMARY KEY,
    school_id        INTEGER      NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    academic_year_id INTEGER      NOT NULL
                     REFERENCES public.academic_years(id) ON DELETE CASCADE,
    prefix           VARCHAR(10)  NOT NULL DEFAULT 'RCP',
    last_sequence    INTEGER      NOT NULL DEFAULT 0,
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_receipt_book_sequence UNIQUE (school_id, academic_year_id)
);

COMMENT ON TABLE public.receipt_book_sequences IS
'Running receipt serial numbers per school per year for cash/offline payments.
Backend must use SELECT ... FOR UPDATE when incrementing to prevent race conditions.
Format: {prefix}/{year_label}/{LPAD(seq, 6, ''0'')} e.g. RCP/2025-26/000047';

ALTER TABLE public.receipt_book_sequences ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "iso_receipt_book_sequences" ON public.receipt_book_sequences;
CREATE POLICY "iso_receipt_book_sequences" ON public.receipt_book_sequences
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

GRANT ALL ON TABLE  public.receipt_book_sequences TO anon;
GRANT ALL ON TABLE  public.receipt_book_sequences TO authenticated;
GRANT ALL ON TABLE  public.receipt_book_sequences TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.receipt_book_sequences_id_seq TO anon;
GRANT USAGE, SELECT ON SEQUENCE public.receipt_book_sequences_id_seq TO authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.receipt_book_sequences_id_seq TO service_role;

-- ─────────────────────────────────────────────────────────────
-- STEP 5: invoice_number_sequences
-- Running counter for invoice numbers per school per year
-- ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.invoice_number_sequences (
    id               SERIAL      PRIMARY KEY,
    school_id        INTEGER     NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    academic_year_id INTEGER     NOT NULL
                     REFERENCES public.academic_years(id) ON DELETE CASCADE,
    last_sequence    INTEGER     NOT NULL DEFAULT 0,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_invoice_number_sequence UNIQUE (school_id, academic_year_id)
);

COMMENT ON TABLE public.invoice_number_sequences IS
'Running invoice number counter per school per year.
Backend uses generate_invoice_number() function which atomically increments this.
Format: {school_code}/{year_label}/{LPAD(seq, 6, ''0'')} e.g. DPS/2025-26/000123';

ALTER TABLE public.invoice_number_sequences ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "iso_invoice_number_sequences" ON public.invoice_number_sequences;
CREATE POLICY "iso_invoice_number_sequences" ON public.invoice_number_sequences
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

GRANT ALL ON TABLE  public.invoice_number_sequences TO anon;
GRANT ALL ON TABLE  public.invoice_number_sequences TO authenticated;
GRANT ALL ON TABLE  public.invoice_number_sequences TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.invoice_number_sequences_id_seq TO anon;
GRANT USAGE, SELECT ON SEQUENCE public.invoice_number_sequences_id_seq TO authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.invoice_number_sequences_id_seq TO service_role;

-- ─────────────────────────────────────────────────────────────
-- STEP 6: generate_invoice_number() function
-- Thread-safe atomic invoice number generation using upsert.
-- Must be called within the same transaction as the invoice INSERT.
-- ─────────────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION public.generate_invoice_number(
    p_school_id        INTEGER,
    p_academic_year_id INTEGER
)
RETURNS VARCHAR
LANGUAGE plpgsql
AS $$
DECLARE
    v_school_code    VARCHAR(10);
    v_year_label     VARCHAR(20);
    v_next_seq       INTEGER;
BEGIN
    SELECT school_code INTO v_school_code
    FROM public.schools
    WHERE school_id = p_school_id;

    IF v_school_code IS NULL THEN
        RAISE EXCEPTION 'School % not found or has no school_code', p_school_id;
    END IF;

    SELECT name INTO v_year_label
    FROM public.academic_years
    WHERE id = p_academic_year_id AND school_id = p_school_id;

    IF v_year_label IS NULL THEN
        RAISE EXCEPTION 'Academic year % not found for school %',
            p_academic_year_id, p_school_id;
    END IF;

    -- Atomic increment: insert on first call, increment on subsequent calls.
    -- Thread-safe because ON CONFLICT DO UPDATE is atomic in PostgreSQL.
    INSERT INTO public.invoice_number_sequences (school_id, academic_year_id, last_sequence)
    VALUES (p_school_id, p_academic_year_id, 1)
    ON CONFLICT (school_id, academic_year_id)
    DO UPDATE SET
        last_sequence = invoice_number_sequences.last_sequence + 1,
        updated_at    = NOW()
    RETURNING last_sequence INTO v_next_seq;

    -- Format: DPS/2025-26/000042
    RETURN v_school_code || '/' || v_year_label || '/' || LPAD(v_next_seq::TEXT, 6, '0');
END;
$$;

COMMENT ON FUNCTION public.generate_invoice_number(INTEGER, INTEGER) IS
'Atomically generates the next invoice number for a school/year.
Thread-safe via upsert — no SELECT FOR UPDATE needed.
Format: {school_code}/{academic_year_name}/{6-digit-padded-sequence}
Example: DPS/2025-26/000042
Must be called inside the same transaction as the invoice INSERT.';

GRANT EXECUTE ON FUNCTION public.generate_invoice_number(INTEGER, INTEGER) TO anon;
GRANT EXECUTE ON FUNCTION public.generate_invoice_number(INTEGER, INTEGER) TO authenticated;
GRANT EXECUTE ON FUNCTION public.generate_invoice_number(INTEGER, INTEGER) TO service_role;

-- ─────────────────────────────────────────────────────────────
-- STEP 7: invoice_pdf_templates
-- Per-school Jinja2 HTML templates for PDF generation via WeasyPrint.
-- Uses pdf_template_type ENUM from migration 20260315090000.
-- ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.invoice_pdf_templates (
    id              SERIAL                      PRIMARY KEY,
    school_id       INTEGER                     NOT NULL
                    REFERENCES public.schools(school_id) ON DELETE CASCADE,
    template_name   VARCHAR(100)                NOT NULL,
    template_type   public.pdf_template_type    NOT NULL DEFAULT 'invoice',
    -- NULL = this is the default template for this type
    -- Set to a component_id for component-specific layouts
    -- (e.g. different header/vendor info on uniform receipts)
    component_id    INTEGER                     DEFAULT NULL
                    REFERENCES public.fee_components(id) ON DELETE SET NULL,
    -- Jinja2 HTML. Available variables include:
    -- {{student_name}}, {{invoice_number}}, {{school_name}},
    -- {{school_logo_url}}, {{items}}, {{total}}, {{balance_due}} etc.
    html_content    TEXT                        NOT NULL,
    -- Optional R2 key if template is also cached in R2 for CDN delivery.
    -- DB is the source of truth; R2 is cache only.
    r2_template_key VARCHAR(500)                DEFAULT NULL,
    is_active       BOOLEAN                     NOT NULL DEFAULT true,
    is_default      BOOLEAN                     NOT NULL DEFAULT false,
    created_by      UUID                        REFERENCES public.profiles(user_id),
    created_at      TIMESTAMPTZ                 NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ                 NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE public.invoice_pdf_templates IS
'Jinja2 HTML templates for WeasyPrint PDF generation (invoices, receipts, vouchers).
is_default = true template per (school_id, template_type) pair is the fallback.
Component-specific templates (component_id IS NOT NULL) override the default for that component only.
DB is source of truth; templates may optionally be cached to R2.';

CREATE INDEX IF NOT EXISTS idx_invoice_pdf_templates_school_type
    ON public.invoice_pdf_templates (school_id, template_type)
    WHERE is_active = true;

ALTER TABLE public.invoice_pdf_templates ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "iso_invoice_pdf_templates" ON public.invoice_pdf_templates;
CREATE POLICY "iso_invoice_pdf_templates" ON public.invoice_pdf_templates
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

GRANT ALL ON TABLE  public.invoice_pdf_templates TO anon;
GRANT ALL ON TABLE  public.invoice_pdf_templates TO authenticated;
GRANT ALL ON TABLE  public.invoice_pdf_templates TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.invoice_pdf_templates_id_seq TO anon;
GRANT USAGE, SELECT ON SEQUENCE public.invoice_pdf_templates_id_seq TO authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.invoice_pdf_templates_id_seq TO service_role;

-- ─────────────────────────────────────────────────────────────
-- VERIFICATION
-- ─────────────────────────────────────────────────────────────
DO $$
DECLARE
    v_inv_status_type  TEXT;
    v_inv_status_default TEXT;
    v_idem_key         BOOLEAN;
    v_idem_idx         BOOLEAN;
    v_base_amount      BOOLEAN;
    v_net_amount       BOOLEAN;
    v_receipt_seq      BOOLEAN;
    v_inv_seq          BOOLEAN;
    v_gen_fn           BOOLEAN;
    v_tmpl_type        TEXT;
BEGIN
    SELECT data_type FROM information_schema.columns
        WHERE table_schema='public' AND table_name='invoices'
          AND column_name='status'
        INTO v_inv_status_type;

    SELECT column_default FROM information_schema.columns
        WHERE table_schema='public' AND table_name='invoices'
          AND column_name='status'
        INTO v_inv_status_default;

    SELECT EXISTS (SELECT 1 FROM information_schema.columns
        WHERE table_schema='public' AND table_name='invoices'
          AND column_name='idempotency_key')
        INTO v_idem_key;

    SELECT EXISTS (SELECT 1 FROM pg_indexes
        WHERE schemaname='public' AND indexname='uq_invoice_idempotency_key')
        INTO v_idem_idx;

    SELECT EXISTS (SELECT 1 FROM information_schema.columns
        WHERE table_schema='public' AND table_name='invoice_items'
          AND column_name='base_amount')
        INTO v_base_amount;

    SELECT EXISTS (SELECT 1 FROM information_schema.columns
        WHERE table_schema='public' AND table_name='invoice_items'
          AND column_name='net_amount')
        INTO v_net_amount;

    SELECT EXISTS (SELECT 1 FROM information_schema.tables
        WHERE table_schema='public' AND table_name='receipt_book_sequences')
        INTO v_receipt_seq;

    SELECT EXISTS (SELECT 1 FROM information_schema.tables
        WHERE table_schema='public' AND table_name='invoice_number_sequences')
        INTO v_inv_seq;

    SELECT EXISTS (SELECT 1 FROM pg_proc WHERE proname='generate_invoice_number')
        INTO v_gen_fn;

    SELECT data_type FROM information_schema.columns
        WHERE table_schema='public' AND table_name='invoice_pdf_templates'
          AND column_name='template_type'
        INTO v_tmpl_type;

    RAISE NOTICE '===== VERIFY: 20260315120000_finance_module_invoices.sql =====';
    RAISE NOTICE 'invoices.status data_type:         % (expected: USER-DEFINED)',    v_inv_status_type;
    RAISE NOTICE 'invoices.status column_default:    % (expected: contains draft)',  v_inv_status_default;
    RAISE NOTICE 'invoices.idempotency_key exists:   % (expected: true)',            v_idem_key;
    RAISE NOTICE 'uq_invoice_idempotency_key index:  % (expected: true)',            v_idem_idx;
    RAISE NOTICE 'invoice_items.base_amount exists:  % (expected: true)',            v_base_amount;
    RAISE NOTICE 'invoice_items.net_amount exists:   % (expected: true)',            v_net_amount;
    RAISE NOTICE 'receipt_book_sequences table:      % (expected: true)',            v_receipt_seq;
    RAISE NOTICE 'invoice_number_sequences table:    % (expected: true)',            v_inv_seq;
    RAISE NOTICE 'generate_invoice_number() fn:      % (expected: true)',            v_gen_fn;
    RAISE NOTICE 'pdf_templates.template_type type:  % (expected: USER-DEFINED)',    v_tmpl_type;
    RAISE NOTICE '===== END VERIFY =====';
END;
$$;

COMMIT;