-- ============================================================
-- Migration: Finance Module — Payment Policy, Overrides & Discounts (v2)
-- File:      20260315110000_finance_module_payment_policy_discounts.sql
-- Created:   2026-03-15
--
-- DEPENDS ON: 20260315090000, 20260315100000
--
-- CHANGES FROM v1:
--   - fee_payment_policies uses ENUMs for payment_mode,
--     late_fee_type, partial_allocation_method
--   - student_fee_overrides uses public.fee_override_type ENUM
--     AND now supports 'amount_override' (not just 'remove')
--     with an override_amount column for the custom price
--   - discounts.scope uses public.fee_discount_scope ENUM
--   - tally_ledger_mappings.voucher_type uses public.tally_voucher_type ENUM
--
-- WHAT THIS DOES:
--   1. Creates fee_payment_policies
--   2. Creates student_fee_overrides (with amount_override support)
--   3. Extends discounts with component scope + time bounds
--   4. Extends student_fee_discounts with component_id + amount_deducted
--   5. Creates tally_ledger_mappings
--
-- SAFE TO RE-RUN: Yes
-- TRANSACTION:    Yes
-- ============================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────
-- STEP 1: fee_payment_policies — all ENUMs
-- ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.fee_payment_policies (
    id                              SERIAL                              PRIMARY KEY,
    school_id                       INTEGER                             NOT NULL
                                    REFERENCES public.schools(school_id) ON DELETE CASCADE,
    academic_year_id                INTEGER                             NOT NULL
                                    REFERENCES public.academic_years(id) ON DELETE CASCADE,
    payment_mode                    public.fee_payment_mode             NOT NULL DEFAULT 'term_based',
    allow_partial_payment           BOOLEAN                             NOT NULL DEFAULT false,
    partial_requires_approval       BOOLEAN                             NOT NULL DEFAULT true,
    -- Minimum % of due invoice that must be paid in one transaction.
    -- NULL = any amount accepted (only valid when allow_partial_payment = true).
    min_partial_payment_pct         NUMERIC(5,2)                        DEFAULT NULL,
    partial_allocation_method       public.fee_partial_allocation_method NOT NULL DEFAULT 'school_choice',
    late_fee_type                   public.fee_late_fee_type            NOT NULL DEFAULT 'flat_per_day',
    -- flat_per_day: rupee amount per day (e.g. 10.00 = ₹10/day)
    -- pct_per_month: percentage of outstanding per month (e.g. 2.00 = 2%/month)
    late_fee_value                  NUMERIC(10,2)                       NOT NULL DEFAULT 0.00,
    late_fee_grace_days             INTEGER                             NOT NULL DEFAULT 0,
    late_fee_max_cap                NUMERIC(10,2)                       DEFAULT NULL,
    is_active                       BOOLEAN                             NOT NULL DEFAULT true,
    created_by                      UUID                                REFERENCES public.profiles(user_id),
    created_at                      TIMESTAMPTZ                         NOT NULL DEFAULT NOW(),
    updated_at                      TIMESTAMPTZ                         NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_fee_payment_policy       UNIQUE (school_id, academic_year_id),
    CONSTRAINT chk_late_fee_value          CHECK (late_fee_value >= 0.00),
    CONSTRAINT chk_grace_days              CHECK (late_fee_grace_days >= 0),
    CONSTRAINT chk_min_partial_pct         CHECK (
        min_partial_payment_pct IS NULL OR
        (min_partial_payment_pct > 0 AND min_partial_payment_pct <= 100)
    )
);

COMMENT ON TABLE public.fee_payment_policies IS
'Per-school per-year configuration for how fees are collected, when late fees apply,
and how partial payments are handled. Must exist before invoices can be generated.';

CREATE INDEX IF NOT EXISTS idx_fee_payment_policies_school_year
    ON public.fee_payment_policies (school_id, academic_year_id) WHERE is_active = true;

DROP TRIGGER IF EXISTS audit_fee_payment_policies_trigger ON public.fee_payment_policies;
CREATE TRIGGER audit_fee_payment_policies_trigger
    AFTER INSERT OR UPDATE OR DELETE ON public.fee_payment_policies
    FOR EACH ROW EXECUTE FUNCTION public.audit_trigger();

ALTER TABLE public.fee_payment_policies ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "iso_fee_payment_policies" ON public.fee_payment_policies;
CREATE POLICY "iso_fee_payment_policies" ON public.fee_payment_policies
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

GRANT ALL ON TABLE  public.fee_payment_policies TO anon;
GRANT ALL ON TABLE  public.fee_payment_policies TO authenticated;
GRANT ALL ON TABLE  public.fee_payment_policies TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.fee_payment_policies_id_seq TO anon;
GRANT USAGE, SELECT ON SEQUENCE public.fee_payment_policies_id_seq TO authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.fee_payment_policies_id_seq TO service_role;

-- ─────────────────────────────────────────────────────────────
-- STEP 2: student_fee_overrides
-- Uses fee_override_type ENUM. Supports both 'remove' and
-- 'amount_override'. This handles:
--   - Student doesn't use transport → remove
--   - Student in Zone B pays ₹800 instead of ₹1200 → amount_override
--   - Student gets negotiated custom uniform price → amount_override
-- ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.student_fee_overrides (
    id               SERIAL                      PRIMARY KEY,
    school_id        INTEGER                     NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    student_id       INTEGER                     NOT NULL
                     REFERENCES public.students(student_id) ON DELETE CASCADE,
    academic_year_id INTEGER                     NOT NULL
                     REFERENCES public.academic_years(id) ON DELETE CASCADE,
    component_id     INTEGER                     NOT NULL
                     REFERENCES public.fee_components(id) ON DELETE CASCADE,
    override_type    public.fee_override_type    NOT NULL DEFAULT 'remove',
    -- Required when override_type = 'amount_override'.
    -- NULL when override_type = 'remove'.
    override_amount  NUMERIC(12,2)               DEFAULT NULL,
    reason           TEXT,
    approved_by      UUID                        REFERENCES public.profiles(user_id),
    effective_from   DATE                        NOT NULL DEFAULT CURRENT_DATE,
    -- NULL = persists for entire academic year
    effective_to     DATE                        DEFAULT NULL,
    is_active        BOOLEAN                     NOT NULL DEFAULT true,
    created_by       UUID                        REFERENCES public.profiles(user_id),
    created_at       TIMESTAMPTZ                 NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_student_fee_override
        UNIQUE (student_id, academic_year_id, component_id),

    -- amount_override requires override_amount to be set and positive
    CONSTRAINT chk_override_amount_required CHECK (
        (override_type = 'remove'          AND override_amount IS NULL) OR
        (override_type = 'amount_override' AND override_amount IS NOT NULL AND override_amount >= 0)
    ),

    CONSTRAINT chk_override_date_range CHECK (
        effective_to IS NULL OR effective_to >= effective_from
    )
);

COMMENT ON TABLE public.student_fee_overrides IS
'Per-student fee component overrides for an academic year.
remove: component excluded from all invoices this year (e.g. no transport used).
amount_override: component billed at override_amount instead of template default
  (e.g. student on Zone B transport pays ₹800 instead of template ₹1200).
Override is permanent for the year unless admin explicitly changes is_active = false.';

COMMENT ON COLUMN public.student_fee_overrides.override_amount IS
'Only set when override_type = ''amount_override''.
This exact rupee amount replaces the template component amount for this student.
Must be >= 0 (0 is allowed, meaning charge ₹0 — equivalent to a 100% waiver).';

CREATE INDEX IF NOT EXISTS idx_student_fee_overrides_student_year
    ON public.student_fee_overrides (student_id, academic_year_id) WHERE is_active = true;
CREATE INDEX IF NOT EXISTS idx_student_fee_overrides_school
    ON public.student_fee_overrides (school_id, academic_year_id);

DROP TRIGGER IF EXISTS audit_student_fee_overrides_trigger ON public.student_fee_overrides;
CREATE TRIGGER audit_student_fee_overrides_trigger
    AFTER INSERT OR UPDATE OR DELETE ON public.student_fee_overrides
    FOR EACH ROW EXECUTE FUNCTION public.audit_trigger();

ALTER TABLE public.student_fee_overrides ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "iso_student_fee_overrides" ON public.student_fee_overrides;
CREATE POLICY "iso_student_fee_overrides" ON public.student_fee_overrides
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

GRANT ALL ON TABLE  public.student_fee_overrides TO anon;
GRANT ALL ON TABLE  public.student_fee_overrides TO authenticated;
GRANT ALL ON TABLE  public.student_fee_overrides TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.student_fee_overrides_id_seq TO anon;
GRANT USAGE, SELECT ON SEQUENCE public.student_fee_overrides_id_seq TO authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.student_fee_overrides_id_seq TO service_role;

-- ─────────────────────────────────────────────────────────────
-- STEP 3: Extend discounts — ENUM for scope
-- ─────────────────────────────────────────────────────────────
ALTER TABLE public.discounts
    ADD COLUMN IF NOT EXISTS scope               public.fee_discount_scope NOT NULL DEFAULT 'template',
    ADD COLUMN IF NOT EXISTS component_id        INTEGER   DEFAULT NULL
                             REFERENCES public.fee_components(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS applicable_months   INTEGER[] DEFAULT NULL,
    ADD COLUMN IF NOT EXISTS applicable_terms    INTEGER[] DEFAULT NULL,
    ADD COLUMN IF NOT EXISTS max_discount_amount NUMERIC(10,2) DEFAULT NULL,
    ADD COLUMN IF NOT EXISTS created_by          UUID      DEFAULT NULL
                             REFERENCES public.profiles(user_id);

-- Enforce: component scope requires component_id
ALTER TABLE public.discounts
    DROP CONSTRAINT IF EXISTS chk_discount_component_scope;
ALTER TABLE public.discounts
    ADD CONSTRAINT chk_discount_component_scope CHECK (
        (scope = 'template' AND component_id IS NULL) OR
        (scope = 'component' AND component_id IS NOT NULL)
    );

CREATE INDEX IF NOT EXISTS idx_discounts_component
    ON public.discounts (component_id) WHERE component_id IS NOT NULL;

COMMENT ON COLUMN public.discounts.scope IS
'template = applied to the total invoice amount. component = applied to a specific fee component only.';
COMMENT ON COLUMN public.discounts.applicable_months IS
'Month numbers (1=Jan…12=Dec) during which this discount is valid. NULL = all months.
Example: [4,5,6,7] = April through July concession only (common for fatherless child concession).';
COMMENT ON COLUMN public.discounts.max_discount_amount IS
'Hard cap in rupees. e.g. 50% discount capped at ₹5000 max. NULL = no cap.';

-- ─────────────────────────────────────────────────────────────
-- STEP 4: Extend student_fee_discounts
-- ─────────────────────────────────────────────────────────────
ALTER TABLE public.student_fee_discounts
    ADD COLUMN IF NOT EXISTS component_id    INTEGER       DEFAULT NULL
                             REFERENCES public.fee_components(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS invoice_id      BIGINT        DEFAULT NULL
                             REFERENCES public.invoices(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS amount_deducted NUMERIC(10,2) DEFAULT NULL,
    ADD COLUMN IF NOT EXISTS valid_from      DATE          DEFAULT NULL,
    ADD COLUMN IF NOT EXISTS valid_to        DATE          DEFAULT NULL;

CREATE INDEX IF NOT EXISTS idx_student_fee_discounts_component
    ON public.student_fee_discounts (component_id) WHERE component_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_student_fee_discounts_invoice
    ON public.student_fee_discounts (invoice_id) WHERE invoice_id IS NOT NULL;

COMMENT ON COLUMN public.student_fee_discounts.amount_deducted IS
'Actual rupee deducted at invoice generation. Stored to avoid re-calculation if discount rules change.';

-- ─────────────────────────────────────────────────────────────
-- STEP 5: tally_ledger_mappings — ENUM for voucher_type
-- ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.tally_ledger_mappings (
    id              SERIAL                      PRIMARY KEY,
    school_id       INTEGER                     NOT NULL
                    REFERENCES public.schools(school_id) ON DELETE CASCADE,
    component_id    INTEGER                     DEFAULT NULL
                    REFERENCES public.fee_components(id) ON DELETE CASCADE,
    voucher_type    public.tally_voucher_type   NOT NULL DEFAULT 'receipt',
    tally_ledger    VARCHAR(100)                NOT NULL,
    tally_group     VARCHAR(100)                DEFAULT NULL,
    is_active       BOOLEAN                     NOT NULL DEFAULT true,
    created_by      UUID                        REFERENCES public.profiles(user_id),
    created_at      TIMESTAMPTZ                 NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_tally_ledger_mapping UNIQUE (school_id, component_id, voucher_type)
);

COMMENT ON TABLE public.tally_ledger_mappings IS
'Maps fee components to Tally ledger names for Tally CSV export.
component_id = NULL = default/fallback mapping for that voucher type when no specific mapping exists.';

CREATE INDEX IF NOT EXISTS idx_tally_ledger_mappings_school
    ON public.tally_ledger_mappings (school_id, voucher_type) WHERE is_active = true;

ALTER TABLE public.tally_ledger_mappings ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "iso_tally_ledger_mappings" ON public.tally_ledger_mappings;
CREATE POLICY "iso_tally_ledger_mappings" ON public.tally_ledger_mappings
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

GRANT ALL ON TABLE  public.tally_ledger_mappings TO anon;
GRANT ALL ON TABLE  public.tally_ledger_mappings TO authenticated;
GRANT ALL ON TABLE  public.tally_ledger_mappings TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.tally_ledger_mappings_id_seq TO anon;
GRANT USAGE, SELECT ON SEQUENCE public.tally_ledger_mappings_id_seq TO authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.tally_ledger_mappings_id_seq TO service_role;

-- ─────────────────────────────────────────────────────────────
-- VERIFICATION
-- ─────────────────────────────────────────────────────────────
DO $$
DECLARE
    v_policy_table    BOOLEAN;
    v_pm_type         TEXT;
    v_overrides       BOOLEAN;
    v_ov_type         TEXT;
    v_ov_amount       BOOLEAN;
    v_disc_scope_type TEXT;
    v_tally_table     BOOLEAN;
    v_tv_type         TEXT;
BEGIN
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='fee_payment_policies') INTO v_policy_table;
    SELECT data_type FROM information_schema.columns WHERE table_schema='public' AND table_name='fee_payment_policies' AND column_name='payment_mode' INTO v_pm_type;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='student_fee_overrides') INTO v_overrides;
    SELECT data_type FROM information_schema.columns WHERE table_schema='public' AND table_name='student_fee_overrides' AND column_name='override_type' INTO v_ov_type;
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='student_fee_overrides' AND column_name='override_amount') INTO v_ov_amount;
    SELECT data_type FROM information_schema.columns WHERE table_schema='public' AND table_name='discounts' AND column_name='scope' INTO v_disc_scope_type;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='tally_ledger_mappings') INTO v_tally_table;
    SELECT data_type FROM information_schema.columns WHERE table_schema='public' AND table_name='tally_ledger_mappings' AND column_name='voucher_type' INTO v_tv_type;

    RAISE NOTICE '===== VERIFY: 20260315110000_finance_module_payment_policy_discounts.sql =====';
    RAISE NOTICE 'fee_payment_policies table:                    % (expected: true)',          v_policy_table;
    RAISE NOTICE 'fee_payment_policies.payment_mode type:        % (expected: USER-DEFINED)',  v_pm_type;
    RAISE NOTICE 'student_fee_overrides table:                   % (expected: true)',          v_overrides;
    RAISE NOTICE 'student_fee_overrides.override_type type:      % (expected: USER-DEFINED)',  v_ov_type;
    RAISE NOTICE 'student_fee_overrides.override_amount exists:  % (expected: true)',          v_ov_amount;
    RAISE NOTICE 'discounts.scope type:                          % (expected: USER-DEFINED)',  v_disc_scope_type;
    RAISE NOTICE 'tally_ledger_mappings table:                   % (expected: true)',          v_tally_table;
    RAISE NOTICE 'tally_ledger_mappings.voucher_type type:       % (expected: USER-DEFINED)',  v_tv_type;
    RAISE NOTICE '===== END VERIFY =====';
END;
$$;

COMMIT;