-- ============================================================
-- Migration: Finance Module — Daily Expense Vouchers (v2)
-- File:      20260315130000_finance_module_expense_vouchers.sql
-- Created:   2026-03-15
--
-- DEPENDS ON: 20260315090000, 20260315100000, 20260315110000, 20260315120000
--
-- CHANGES FROM v1:
--   - expense_vouchers.status uses public.expense_voucher_status ENUM
--   - expense_vouchers.tally_voucher_type uses public.tally_voucher_type ENUM
--   - Removed VARCHAR+CHECK constraints for those columns
--
-- SAFE TO RE-RUN: Yes
-- TRANSACTION:    Yes
-- ============================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────
-- STEP 1: expense_categories
-- ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.expense_categories (
    id                SERIAL       PRIMARY KEY,
    school_id         INTEGER      NOT NULL
                      REFERENCES public.schools(school_id) ON DELETE CASCADE,
    name              VARCHAR(100) NOT NULL,
    description       TEXT         DEFAULT NULL,
    tally_ledger_name VARCHAR(100) DEFAULT NULL,
    is_active         BOOLEAN      NOT NULL DEFAULT true,
    created_by        UUID         REFERENCES public.profiles(user_id),
    created_at        TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_expense_category_name UNIQUE (school_id, name)
);

COMMENT ON TABLE public.expense_categories IS
'Configurable cost centers for expense vouchers (Transport, Hospitality, Admin, Academic etc.)
Used for ad-hoc filtering in expense reports and Tally CSV export.';

CREATE INDEX IF NOT EXISTS idx_expense_categories_school
    ON public.expense_categories (school_id) WHERE is_active = true;

ALTER TABLE public.expense_categories ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "iso_expense_categories" ON public.expense_categories;
CREATE POLICY "iso_expense_categories" ON public.expense_categories
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );
GRANT ALL ON TABLE  public.expense_categories TO anon;
GRANT ALL ON TABLE  public.expense_categories TO authenticated;
GRANT ALL ON TABLE  public.expense_categories TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.expense_categories_id_seq TO anon;
GRANT USAGE, SELECT ON SEQUENCE public.expense_categories_id_seq TO authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.expense_categories_id_seq TO service_role;

-- ─────────────────────────────────────────────────────────────
-- STEP 2: voucher_number_sequences
-- ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.voucher_number_sequences (
    id               SERIAL       PRIMARY KEY,
    school_id        INTEGER      NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    academic_year_id INTEGER      NOT NULL
                     REFERENCES public.academic_years(id) ON DELETE CASCADE,
    prefix           VARCHAR(10)  NOT NULL DEFAULT 'EXP',
    last_sequence    INTEGER      NOT NULL DEFAULT 0,
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_voucher_number_sequence UNIQUE (school_id, academic_year_id, prefix)
);

COMMENT ON TABLE public.voucher_number_sequences IS
'Running counters for expense voucher numbers per school per year.
Format: {prefix}/{year_label}/{LPAD(seq, 6, ''0'')} → EXP/2025-26/000042';

ALTER TABLE public.voucher_number_sequences ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "iso_voucher_number_sequences" ON public.voucher_number_sequences;
CREATE POLICY "iso_voucher_number_sequences" ON public.voucher_number_sequences
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );
GRANT ALL ON TABLE  public.voucher_number_sequences TO anon;
GRANT ALL ON TABLE  public.voucher_number_sequences TO authenticated;
GRANT ALL ON TABLE  public.voucher_number_sequences TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.voucher_number_sequences_id_seq TO anon;
GRANT USAGE, SELECT ON SEQUENCE public.voucher_number_sequences_id_seq TO authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.voucher_number_sequences_id_seq TO service_role;

-- ─────────────────────────────────────────────────────────────
-- STEP 3: generate_voucher_number()
-- ─────────────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION public.generate_voucher_number(
    p_school_id        INTEGER,
    p_academic_year_id INTEGER,
    p_prefix           VARCHAR DEFAULT 'EXP'
)
RETURNS VARCHAR
LANGUAGE plpgsql
AS $$
DECLARE
    v_year_label VARCHAR(20);
    v_next_seq   INTEGER;
BEGIN
    SELECT name INTO v_year_label FROM public.academic_years
    WHERE id = p_academic_year_id AND school_id = p_school_id;
    IF v_year_label IS NULL THEN
        RAISE EXCEPTION 'Academic year % not found for school %', p_academic_year_id, p_school_id;
    END IF;

    INSERT INTO public.voucher_number_sequences (school_id, academic_year_id, prefix, last_sequence)
    VALUES (p_school_id, p_academic_year_id, p_prefix, 1)
    ON CONFLICT (school_id, academic_year_id, prefix)
    DO UPDATE SET last_sequence = voucher_number_sequences.last_sequence + 1, updated_at = NOW()
    RETURNING last_sequence INTO v_next_seq;

    RETURN p_prefix || '/' || v_year_label || '/' || LPAD(v_next_seq::TEXT, 6, '0');
END;
$$;

GRANT EXECUTE ON FUNCTION public.generate_voucher_number(INTEGER, INTEGER, VARCHAR) TO anon;
GRANT EXECUTE ON FUNCTION public.generate_voucher_number(INTEGER, INTEGER, VARCHAR) TO authenticated;
GRANT EXECUTE ON FUNCTION public.generate_voucher_number(INTEGER, INTEGER, VARCHAR) TO service_role;

-- ─────────────────────────────────────────────────────────────
-- STEP 4: expense_vouchers — ENUMs for status and tally_voucher_type
-- ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.expense_vouchers (
    id                  BIGSERIAL                       PRIMARY KEY,
    school_id           INTEGER                         NOT NULL
                        REFERENCES public.schools(school_id) ON DELETE CASCADE,
    academic_year_id    INTEGER                         NOT NULL
                        REFERENCES public.academic_years(id) ON DELETE CASCADE,
    voucher_number      VARCHAR(50)                     NOT NULL,
    title               VARCHAR(255)                    NOT NULL,
    description         TEXT                            DEFAULT NULL,
    category_id         INTEGER                         NOT NULL
                        REFERENCES public.expense_categories(id) ON DELETE RESTRICT,
    amount              NUMERIC(12,2)                   NOT NULL,
    -- Payment method stored as VARCHAR because it shares a domain with payments.method
    -- and we keep them consistent. The payment_channel_type ENUM is on payments table.
    payment_method      VARCHAR(20)                     NOT NULL,
    payment_date        DATE                            NOT NULL DEFAULT CURRENT_DATE,
    payee_name          VARCHAR(255)                    DEFAULT NULL,
    reference_number    VARCHAR(100)                    DEFAULT NULL,
    receipt_r2_key      VARCHAR(500)                    DEFAULT NULL,
    tally_voucher_type  public.tally_voucher_type       NOT NULL DEFAULT 'payment',
    status              public.expense_voucher_status   NOT NULL DEFAULT 'pending',
    created_by          UUID                            NOT NULL
                        REFERENCES public.profiles(user_id),
    approved_by         UUID                            DEFAULT NULL
                        REFERENCES public.profiles(user_id),
    approved_at         TIMESTAMPTZ                     DEFAULT NULL,
    approval_notes      TEXT                            DEFAULT NULL,
    is_tally_reportable BOOLEAN                         NOT NULL DEFAULT true,
    created_at          TIMESTAMPTZ                     NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ                     NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_expense_voucher_number UNIQUE (school_id, voucher_number),
    CONSTRAINT chk_voucher_amount CHECK (amount > 0),
    CONSTRAINT chk_voucher_payment_method CHECK (
        payment_method IN ('cash', 'upi', 'neft', 'rtgs', 'cheque', 'dd', 'card', 'other')
    ),
    CONSTRAINT chk_voucher_approval_consistency CHECK (
        (status = 'pending') OR
        (status IN ('approved', 'rejected') AND approved_by IS NOT NULL AND approved_at IS NOT NULL)
    )
);

COMMENT ON TABLE public.expense_vouchers IS
'Daily expense vouchers. Accountant creates → principal notified via FCM → approves/rejects async.
Funds disbursed immediately (non-blocking). Approval is for audit compliance, not fund control.
Printable at any time with accountant + principal signature lines.';

CREATE INDEX IF NOT EXISTS idx_expense_vouchers_school_date
    ON public.expense_vouchers (school_id, payment_date DESC);
CREATE INDEX IF NOT EXISTS idx_expense_vouchers_category
    ON public.expense_vouchers (category_id);
CREATE INDEX IF NOT EXISTS idx_expense_vouchers_pending
    ON public.expense_vouchers (school_id, status) WHERE status = 'pending';

CREATE OR REPLACE FUNCTION public.set_updated_at_expense_vouchers()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$;

DROP TRIGGER IF EXISTS trg_expense_vouchers_updated_at ON public.expense_vouchers;
CREATE TRIGGER trg_expense_vouchers_updated_at
    BEFORE UPDATE ON public.expense_vouchers
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at_expense_vouchers();

DROP TRIGGER IF EXISTS audit_expense_vouchers_trigger ON public.expense_vouchers;
CREATE TRIGGER audit_expense_vouchers_trigger
    AFTER INSERT OR UPDATE OR DELETE ON public.expense_vouchers
    FOR EACH ROW EXECUTE FUNCTION public.audit_trigger();

ALTER TABLE public.expense_vouchers ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "iso_expense_vouchers" ON public.expense_vouchers;
CREATE POLICY "iso_expense_vouchers" ON public.expense_vouchers
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );
GRANT ALL ON TABLE  public.expense_vouchers TO anon;
GRANT ALL ON TABLE  public.expense_vouchers TO authenticated;
GRANT ALL ON TABLE  public.expense_vouchers TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.expense_vouchers_id_seq TO anon;
GRANT USAGE, SELECT ON SEQUENCE public.expense_vouchers_id_seq TO authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.expense_vouchers_id_seq TO service_role;

-- ─────────────────────────────────────────────────────────────
-- VERIFICATION
-- ─────────────────────────────────────────────────────────────
DO $$
DECLARE
    v_categories   BOOLEAN;
    v_voucher_seq  BOOLEAN;
    v_gen_fn       BOOLEAN;
    v_vouchers     BOOLEAN;
    v_status_type  TEXT;
    v_tally_type   TEXT;
BEGIN
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='expense_categories') INTO v_categories;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='voucher_number_sequences') INTO v_voucher_seq;
    SELECT EXISTS (SELECT 1 FROM pg_proc WHERE proname='generate_voucher_number') INTO v_gen_fn;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='expense_vouchers') INTO v_vouchers;
    SELECT data_type FROM information_schema.columns WHERE table_schema='public' AND table_name='expense_vouchers' AND column_name='status' INTO v_status_type;
    SELECT data_type FROM information_schema.columns WHERE table_schema='public' AND table_name='expense_vouchers' AND column_name='tally_voucher_type' INTO v_tally_type;

    RAISE NOTICE '===== VERIFY: 20260315130000_finance_module_expense_vouchers.sql =====';
    RAISE NOTICE 'expense_categories table:           % (expected: true)',          v_categories;
    RAISE NOTICE 'voucher_number_sequences table:     % (expected: true)',          v_voucher_seq;
    RAISE NOTICE 'generate_voucher_number() fn:       % (expected: true)',          v_gen_fn;
    RAISE NOTICE 'expense_vouchers table:             % (expected: true)',          v_vouchers;
    RAISE NOTICE 'expense_vouchers.status type:       % (expected: USER-DEFINED)',  v_status_type;
    RAISE NOTICE 'expense_vouchers.tally_voucher_type:% (expected: USER-DEFINED)',  v_tally_type;
    RAISE NOTICE '===== END VERIFY =====';
END;
$$;

COMMIT;