-- ============================================================
-- Migration: Finance Module — Payments, Late Fees & Transport Zones (v2)
-- File:      20260315140000_finance_module_payments_late_fees.sql
-- Created:   2026-03-15
--
-- DEPENDS ON: 20260315090000 through 20260315130000
--
-- CHANGES FROM v1:
--   - payments.payment_channel uses public.payment_channel_type ENUM
--   - fee_late_fee_log.status uses public.late_fee_log_status ENUM
--   - NEW: transport_fee_zones table for distance/zone-based pricing
--   - NEW: fee_zone_id added to transport_stops
--   - NEW: student_transport_fee_zone_log for mid-year zone changes
--
-- WHAT THIS DOES:
--   1. Extends payments: is_offline, receipt_number, payment_channel (ENUM)
--   2. Extends payment_allocations: component_id for split tracking
--   3. Creates fee_late_fee_log with ENUM status
--   4. Extends fee_terms: term_number, grace_days
--   5. Creates transport_fee_zones (school-scoped, year-scoped)
--   6. Adds fee_zone_id to transport_stops
--   7. Creates student_transport_fee_zone_log for audit trail
--
-- SAFE TO RE-RUN: Yes
-- TRANSACTION:    Yes
-- ============================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────
-- STEP 1: Extend payments — ENUM for payment_channel
-- ─────────────────────────────────────────────────────────────
ALTER TABLE public.payments
    ADD COLUMN IF NOT EXISTS is_offline       BOOLEAN                         NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS receipt_number   VARCHAR(50)                     DEFAULT NULL,
    ADD COLUMN IF NOT EXISTS payment_channel  public.payment_channel_type     DEFAULT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_payments_receipt_number
    ON public.payments (school_id, receipt_number)
    WHERE receipt_number IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_payments_offline_report
    ON public.payments (school_id, payment_date DESC)
    WHERE is_offline = true;

COMMENT ON COLUMN public.payments.is_offline IS
'true = manually recorded by accountant (cash, cheque, NEFT at school counter).
false = automated via Razorpay webhook.';
COMMENT ON COLUMN public.payments.receipt_number IS
'Cash/offline receipt serial: RCP/2025-26/000047. From receipt_book_sequences. NULL for online payments.';
COMMENT ON COLUMN public.payments.payment_channel IS
'Granular channel. online_razorpay = parent self-served via app. *_at_school = manually recorded.';

-- ─────────────────────────────────────────────────────────────
-- STEP 2: Extend payment_allocations — component-level split
-- ─────────────────────────────────────────────────────────────
ALTER TABLE public.payment_allocations
    ADD COLUMN IF NOT EXISTS component_id  INTEGER DEFAULT NULL
                             REFERENCES public.fee_components(id) ON DELETE SET NULL,
    ADD COLUMN IF NOT EXISTS notes         TEXT    DEFAULT NULL;

CREATE INDEX IF NOT EXISTS idx_payment_allocations_component
    ON public.payment_allocations (component_id) WHERE component_id IS NOT NULL;

COMMENT ON COLUMN public.payment_allocations.component_id IS
'Set when partial_allocation_method = school_choice or fifo_priority.
Links this allocation amount to a specific fee component for component-wise collection reports.';

-- ─────────────────────────────────────────────────────────────
-- STEP 3: fee_late_fee_log — ENUM for status
-- ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.fee_late_fee_log (
    id               BIGSERIAL                   PRIMARY KEY,
    school_id        INTEGER                     NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    invoice_id       BIGINT                      NOT NULL
                     REFERENCES public.invoices(id) ON DELETE CASCADE,
    computation_date DATE                        NOT NULL DEFAULT CURRENT_DATE,
    days_overdue     INTEGER                     NOT NULL DEFAULT 0,
    computed_amount  NUMERIC(12,2)               NOT NULL DEFAULT 0.00,
    applied_amount   NUMERIC(12,2)               NOT NULL DEFAULT 0.00,
    is_waived        BOOLEAN                     NOT NULL DEFAULT false,
    waived_amount    NUMERIC(12,2)               NOT NULL DEFAULT 0.00,
    waiver_reason    TEXT                        DEFAULT NULL,
    waived_by        UUID                        DEFAULT NULL
                     REFERENCES public.profiles(user_id),
    computed_by      UUID                        DEFAULT NULL
                     REFERENCES public.profiles(user_id),
    status           public.late_fee_log_status  NOT NULL DEFAULT 'pending',
    created_at       TIMESTAMPTZ                 NOT NULL DEFAULT NOW(),

    CONSTRAINT chk_late_fee_amounts CHECK (
        computed_amount >= 0 AND
        applied_amount  >= 0 AND
        waived_amount   >= 0
    )
);

COMMENT ON TABLE public.fee_late_fee_log IS
'Audit trail for late fee computation events. Nightly cron inserts rows with status=pending.
Accountant applies (status=applied) or waives (status=waived) with reason.
Applying updates invoices.late_fee_applied and invoices.total_amount.';

CREATE INDEX IF NOT EXISTS idx_late_fee_log_invoice
    ON public.fee_late_fee_log (invoice_id, computation_date DESC);
CREATE INDEX IF NOT EXISTS idx_late_fee_log_pending
    ON public.fee_late_fee_log (school_id, status) WHERE status = 'pending';

DROP TRIGGER IF EXISTS audit_fee_late_fee_log_trigger ON public.fee_late_fee_log;
CREATE TRIGGER audit_fee_late_fee_log_trigger
    AFTER INSERT OR UPDATE OR DELETE ON public.fee_late_fee_log
    FOR EACH ROW EXECUTE FUNCTION public.audit_trigger();

ALTER TABLE public.fee_late_fee_log ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "iso_fee_late_fee_log" ON public.fee_late_fee_log;
CREATE POLICY "iso_fee_late_fee_log" ON public.fee_late_fee_log
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );
GRANT ALL ON TABLE  public.fee_late_fee_log TO anon;
GRANT ALL ON TABLE  public.fee_late_fee_log TO authenticated;
GRANT ALL ON TABLE  public.fee_late_fee_log TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.fee_late_fee_log_id_seq TO anon;
GRANT USAGE, SELECT ON SEQUENCE public.fee_late_fee_log_id_seq TO authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.fee_late_fee_log_id_seq TO service_role;

-- ─────────────────────────────────────────────────────────────
-- STEP 4: Extend fee_terms
-- ─────────────────────────────────────────────────────────────
ALTER TABLE public.fee_terms
    ADD COLUMN IF NOT EXISTS term_number INTEGER NOT NULL DEFAULT 1,
    ADD COLUMN IF NOT EXISTS is_active   BOOLEAN NOT NULL DEFAULT true,
    ADD COLUMN IF NOT EXISTS grace_days  INTEGER NOT NULL DEFAULT 0;

COMMENT ON COLUMN public.fee_terms.term_number IS
'Ordering within the academic year. 1 = first term. Used to restrict annual components to term 1 only.';
COMMENT ON COLUMN public.fee_terms.grace_days IS
'Days after due_date before late fees apply for this specific term. Overrides global policy grace_days.';

-- ─────────────────────────────────────────────────────────────
-- STEP 5: transport_fee_zones
--
-- Solves the distance-based transport fee problem.
-- Each school defines its own zones independently (per your answer).
-- Example: Blossom School, Bagalgunte defines:
--   Zone A: Nearby (Bagalgunte, Jalahalli) → ₹800/term
--   Zone B: Mid (Hesarghatta, Malleshwaram) → ₹1200/term
--   Zone C: Far (Rajajinagar, Basaveshwara) → ₹1500/term
--
-- Zone price is per academic year so prices can change year to year.
-- Each stop is linked to a zone. Student → stop → zone → price.
-- Invoice generation: if component.is_zone_priced = true, look up
-- student's pickup_stop_id → transport_stops.fee_zone_id → zone.amount.
-- ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.transport_fee_zones (
    id               SERIAL       PRIMARY KEY,
    school_id        INTEGER      NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    academic_year_id INTEGER      NOT NULL
                     REFERENCES public.academic_years(id) ON DELETE CASCADE,
    zone_name        VARCHAR(100) NOT NULL,
    description      VARCHAR(255) DEFAULT NULL,
    -- The rupee amount charged per billing term for this zone.
    -- For annual billing, this is charged once in term 1 only.
    amount           NUMERIC(12,2) NOT NULL,
    is_active        BOOLEAN      NOT NULL DEFAULT true,
    display_order    INTEGER      NOT NULL DEFAULT 0,
    created_by       UUID         REFERENCES public.profiles(user_id),
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_transport_fee_zone UNIQUE (school_id, academic_year_id, zone_name),
    CONSTRAINT chk_zone_amount CHECK (amount >= 0)
);

COMMENT ON TABLE public.transport_fee_zones IS
'Distance-based transport fee zones defined per school per academic year.
Each school defines their own zone names and prices independently.
Example: Zone A (nearby) = ₹800/term, Zone B (mid) = ₹1200/term, Zone C (far) = ₹1500/term.
Stops are linked to zones. Student → assigned_stop → fee_zone_id → zone amount.
Invoice generation uses zone amount when fee_components.is_zone_priced = true.';

COMMENT ON COLUMN public.transport_fee_zones.amount IS
'Rupee amount charged per billing term for this zone.
For annual-frequency transport: charged in term 1 only.
For per_term-frequency transport: charged every term.';

CREATE INDEX IF NOT EXISTS idx_transport_fee_zones_school_year
    ON public.transport_fee_zones (school_id, academic_year_id) WHERE is_active = true;

DROP TRIGGER IF EXISTS audit_transport_fee_zones_trigger ON public.transport_fee_zones;
CREATE TRIGGER audit_transport_fee_zones_trigger
    AFTER INSERT OR UPDATE OR DELETE ON public.transport_fee_zones
    FOR EACH ROW EXECUTE FUNCTION public.audit_trigger();

ALTER TABLE public.transport_fee_zones ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "iso_transport_fee_zones" ON public.transport_fee_zones;
CREATE POLICY "iso_transport_fee_zones" ON public.transport_fee_zones
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );
GRANT ALL ON TABLE  public.transport_fee_zones TO anon;
GRANT ALL ON TABLE  public.transport_fee_zones TO authenticated;
GRANT ALL ON TABLE  public.transport_fee_zones TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.transport_fee_zones_id_seq TO anon;
GRANT USAGE, SELECT ON SEQUENCE public.transport_fee_zones_id_seq TO authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.transport_fee_zones_id_seq TO service_role;

-- ─────────────────────────────────────────────────────────────
-- STEP 6: Add fee_zone_id to transport_stops
-- This replaces the unused fee_category VARCHAR column.
-- We keep fee_category for backward compatibility (old data may be
-- in it) but new code should use fee_zone_id.
-- ─────────────────────────────────────────────────────────────
ALTER TABLE public.transport_stops
    ADD COLUMN IF NOT EXISTS fee_zone_id INTEGER DEFAULT NULL
                             REFERENCES public.transport_fee_zones(id) ON DELETE SET NULL;

COMMENT ON COLUMN public.transport_stops.fee_zone_id IS
'Links this stop to a transport fee zone for zone-priced transport components.
Invoice generation path: student.pickup_stop_id → transport_stops.fee_zone_id → transport_fee_zones.amount.
NULL = stop has no zone assigned (student gets template default or override amount).';

COMMENT ON COLUMN public.transport_stops.fee_category IS
'DEPRECATED. Replaced by fee_zone_id FK to transport_fee_zones.
Kept for backward compatibility. Do not use in new code.';

CREATE INDEX IF NOT EXISTS idx_transport_stops_fee_zone
    ON public.transport_stops (fee_zone_id) WHERE fee_zone_id IS NOT NULL;

-- ─────────────────────────────────────────────────────────────
-- STEP 7: student_transport_fee_zone_log
-- Audit trail for zone changes mid-year.
-- Per your answer: old invoices stay unchanged, new zone applies
-- from next invoice only. This table records the change history.
-- ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.student_transport_fee_zone_log (
    id               BIGSERIAL    PRIMARY KEY,
    school_id        INTEGER      NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    student_id       INTEGER      NOT NULL
                     REFERENCES public.students(student_id) ON DELETE CASCADE,
    academic_year_id INTEGER      NOT NULL
                     REFERENCES public.academic_years(id),
    old_stop_id      INTEGER      DEFAULT NULL
                     REFERENCES public.transport_stops(id) ON DELETE SET NULL,
    new_stop_id      INTEGER      DEFAULT NULL
                     REFERENCES public.transport_stops(id) ON DELETE SET NULL,
    old_zone_id      INTEGER      DEFAULT NULL
                     REFERENCES public.transport_fee_zones(id) ON DELETE SET NULL,
    new_zone_id      INTEGER      DEFAULT NULL
                     REFERENCES public.transport_fee_zones(id) ON DELETE SET NULL,
    effective_from   DATE         NOT NULL DEFAULT CURRENT_DATE,
    change_reason    TEXT         DEFAULT NULL,
    changed_by       UUID         REFERENCES public.profiles(user_id),
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE public.student_transport_fee_zone_log IS
'Audit trail for mid-year transport stop/zone changes.
Existing invoices are immutable — zone change applies from next invoice generation only.
Backend InvoiceGenerationService reads the student''s CURRENT stop at generation time.
This log is for reporting and dispute resolution only.';

CREATE INDEX IF NOT EXISTS idx_transport_zone_log_student
    ON public.student_transport_fee_zone_log (student_id, academic_year_id);

ALTER TABLE public.student_transport_fee_zone_log ENABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "iso_student_transport_fee_zone_log" ON public.student_transport_fee_zone_log;
CREATE POLICY "iso_student_transport_fee_zone_log" ON public.student_transport_fee_zone_log
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );
GRANT ALL ON TABLE  public.student_transport_fee_zone_log TO anon;
GRANT ALL ON TABLE  public.student_transport_fee_zone_log TO authenticated;
GRANT ALL ON TABLE  public.student_transport_fee_zone_log TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.student_transport_fee_zone_log_id_seq TO anon;
GRANT USAGE, SELECT ON SEQUENCE public.student_transport_fee_zone_log_id_seq TO authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.student_transport_fee_zone_log_id_seq TO service_role;

-- ─────────────────────────────────────────────────────────────
-- VERIFICATION
-- ─────────────────────────────────────────────────────────────
DO $$
DECLARE
    v_is_offline       BOOLEAN;
    v_channel_type     TEXT;
    v_alloc_component  BOOLEAN;
    v_late_log         BOOLEAN;
    v_late_status_type TEXT;
    v_term_number      BOOLEAN;
    v_zones_table      BOOLEAN;
    v_stop_zone_id     BOOLEAN;
    v_zone_log         BOOLEAN;
BEGIN
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='payments' AND column_name='is_offline') INTO v_is_offline;
    SELECT data_type FROM information_schema.columns WHERE table_schema='public' AND table_name='payments' AND column_name='payment_channel' INTO v_channel_type;
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='payment_allocations' AND column_name='component_id') INTO v_alloc_component;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='fee_late_fee_log') INTO v_late_log;
    SELECT data_type FROM information_schema.columns WHERE table_schema='public' AND table_name='fee_late_fee_log' AND column_name='status' INTO v_late_status_type;
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='fee_terms' AND column_name='term_number') INTO v_term_number;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='transport_fee_zones') INTO v_zones_table;
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='transport_stops' AND column_name='fee_zone_id') INTO v_stop_zone_id;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='student_transport_fee_zone_log') INTO v_zone_log;

    RAISE NOTICE '===== VERIFY: 20260315140000_finance_module_payments_late_fees.sql =====';
    RAISE NOTICE 'payments.is_offline column:             % (expected: true)',          v_is_offline;
    RAISE NOTICE 'payments.payment_channel type:          % (expected: USER-DEFINED)',  v_channel_type;
    RAISE NOTICE 'payment_allocations.component_id:       % (expected: true)',          v_alloc_component;
    RAISE NOTICE 'fee_late_fee_log table:                  % (expected: true)',          v_late_log;
    RAISE NOTICE 'fee_late_fee_log.status type:            % (expected: USER-DEFINED)',  v_late_status_type;
    RAISE NOTICE 'fee_terms.term_number column:            % (expected: true)',          v_term_number;
    RAISE NOTICE 'transport_fee_zones table:               % (expected: true)',          v_zones_table;
    RAISE NOTICE 'transport_stops.fee_zone_id column:      % (expected: true)',          v_stop_zone_id;
    RAISE NOTICE 'student_transport_fee_zone_log table:    % (expected: true)',          v_zone_log;
    RAISE NOTICE '===== END VERIFY =====';
END;
$$;

COMMIT;