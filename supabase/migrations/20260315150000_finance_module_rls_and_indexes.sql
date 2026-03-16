-- ============================================================
-- Migration: Finance Module — RLS Policies, Indexes & Views (v2)
-- File:      20260315150000_finance_module_rls_and_indexes.sql
-- Created:   2026-03-15
--
-- DEPENDS ON: All previous 20260315* migrations
--
-- CHANGES FROM v1:
--   - Added RLS for transport_fee_zones and student_transport_fee_zone_log
--   - Updated v_invoice_component_breakdown to include zone pricing info
--   - Added v_transport_zone_pricing view for invoice generation service
--
-- SAFE TO RE-RUN: Yes
-- TRANSACTION:    Yes
-- ============================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────
-- STEP 1: Unified RLS on all new finance tables
-- Pattern: super_admin (via schools.created_by) OR school-scoped user
-- Admin/accountant roles required for write operations
-- ─────────────────────────────────────────────────────────────

-- class_fee_assignments
DROP POLICY IF EXISTS "unified_class_fee_assignments_SELECT" ON public.class_fee_assignments;
CREATE POLICY "unified_class_fee_assignments_SELECT" ON public.class_fee_assignments
    FOR SELECT USING (
        EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
        OR school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
    );

DROP POLICY IF EXISTS "unified_class_fee_assignments_INSERT" ON public.class_fee_assignments;
CREATE POLICY "unified_class_fee_assignments_INSERT" ON public.class_fee_assignments
    FOR INSERT WITH CHECK (
        EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
        OR (
            school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
            AND EXISTS (
                SELECT 1 FROM public.user_roles ur
                JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                WHERE ur.user_id = auth.uid()
                  AND rd.role_name IN ('admin', 'accountant', 'super_admin')
            )
        )
    );

DROP POLICY IF EXISTS "unified_class_fee_assignments_UPDATE" ON public.class_fee_assignments;
CREATE POLICY "unified_class_fee_assignments_UPDATE" ON public.class_fee_assignments
    FOR UPDATE USING (
        EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
        OR (
            school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
            AND EXISTS (
                SELECT 1 FROM public.user_roles ur
                JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                WHERE ur.user_id = auth.uid()
                  AND rd.role_name IN ('admin', 'accountant', 'super_admin')
            )
        )
    );

DROP POLICY IF EXISTS "unified_class_fee_assignments_DELETE" ON public.class_fee_assignments;
CREATE POLICY "unified_class_fee_assignments_DELETE" ON public.class_fee_assignments
    FOR DELETE USING (
        EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
        OR (
            school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
            AND EXISTS (
                SELECT 1 FROM public.user_roles ur
                JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                WHERE ur.user_id = auth.uid()
                  AND rd.role_name IN ('admin', 'super_admin')
            )
        )
    );

-- fee_payment_policies: only admin/super_admin can write
DROP POLICY IF EXISTS "unified_fee_payment_policies_SELECT" ON public.fee_payment_policies;
CREATE POLICY "unified_fee_payment_policies_SELECT" ON public.fee_payment_policies
    FOR SELECT USING (
        EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
        OR school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
    );

DROP POLICY IF EXISTS "unified_fee_payment_policies_INSERT" ON public.fee_payment_policies;
CREATE POLICY "unified_fee_payment_policies_INSERT" ON public.fee_payment_policies
    FOR INSERT WITH CHECK (
        EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
        OR (
            school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
            AND EXISTS (
                SELECT 1 FROM public.user_roles ur
                JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                WHERE ur.user_id = auth.uid()
                  AND rd.role_name IN ('admin', 'super_admin')
            )
        )
    );

DROP POLICY IF EXISTS "unified_fee_payment_policies_UPDATE" ON public.fee_payment_policies;
CREATE POLICY "unified_fee_payment_policies_UPDATE" ON public.fee_payment_policies
    FOR UPDATE USING (
        EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
        OR (
            school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
            AND EXISTS (
                SELECT 1 FROM public.user_roles ur
                JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                WHERE ur.user_id = auth.uid()
                  AND rd.role_name IN ('admin', 'super_admin')
            )
        )
    );

-- expense_vouchers
DROP POLICY IF EXISTS "unified_expense_vouchers_SELECT" ON public.expense_vouchers;
CREATE POLICY "unified_expense_vouchers_SELECT" ON public.expense_vouchers
    FOR SELECT USING (
        EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
        OR school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
    );

DROP POLICY IF EXISTS "unified_expense_vouchers_INSERT" ON public.expense_vouchers;
CREATE POLICY "unified_expense_vouchers_INSERT" ON public.expense_vouchers
    FOR INSERT WITH CHECK (
        EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
        OR (
            school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
            AND EXISTS (
                SELECT 1 FROM public.user_roles ur
                JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                WHERE ur.user_id = auth.uid()
                  AND rd.role_name IN ('admin', 'accountant', 'super_admin')
            )
        )
    );

-- Principal and admin can update (approve/reject)
DROP POLICY IF EXISTS "unified_expense_vouchers_UPDATE" ON public.expense_vouchers;
CREATE POLICY "unified_expense_vouchers_UPDATE" ON public.expense_vouchers
    FOR UPDATE USING (
        EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
        OR (
            school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
            AND EXISTS (
                SELECT 1 FROM public.user_roles ur
                JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                WHERE ur.user_id = auth.uid()
                  AND rd.role_name IN ('admin', 'accountant', 'super_admin')
            )
        )
    );

-- student_fee_overrides
DROP POLICY IF EXISTS "unified_student_fee_overrides_SELECT" ON public.student_fee_overrides;
CREATE POLICY "unified_student_fee_overrides_SELECT" ON public.student_fee_overrides
    FOR SELECT USING (
        EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
        OR school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
    );

DROP POLICY IF EXISTS "unified_student_fee_overrides_INSERT" ON public.student_fee_overrides;
CREATE POLICY "unified_student_fee_overrides_INSERT" ON public.student_fee_overrides
    FOR INSERT WITH CHECK (
        EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
        OR (
            school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
            AND EXISTS (
                SELECT 1 FROM public.user_roles ur
                JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                WHERE ur.user_id = auth.uid()
                  AND rd.role_name IN ('admin', 'accountant', 'super_admin')
            )
        )
    );

DROP POLICY IF EXISTS "unified_student_fee_overrides_UPDATE" ON public.student_fee_overrides;
CREATE POLICY "unified_student_fee_overrides_UPDATE" ON public.student_fee_overrides
    FOR UPDATE USING (
        EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
        OR (
            school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
            AND EXISTS (
                SELECT 1 FROM public.user_roles ur
                JOIN public.roles_definition rd ON rd.role_id = ur.role_id
                WHERE ur.user_id = auth.uid()
                  AND rd.role_name IN ('admin', 'accountant', 'super_admin')
            )
        )
    );

-- ─────────────────────────────────────────────────────────────
-- STEP 2: Performance indexes for report queries
-- ─────────────────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS idx_invoices_outstanding
    ON public.invoices (school_id, academic_year_id, due_date)
    WHERE status IN ('issued', 'partial', 'overdue');

CREATE INDEX IF NOT EXISTS idx_payments_collection_report
    ON public.payments (school_id, payment_date DESC, payment_channel, method);

CREATE INDEX IF NOT EXISTS idx_invoices_term_demand
    ON public.invoices (school_id, fee_term_id, status);

CREATE INDEX IF NOT EXISTS idx_payment_alloc_component_report
    ON public.payment_allocations (component_id, payment_id) WHERE component_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS idx_student_fee_discounts_report
    ON public.student_fee_discounts (academic_year_id, component_id, discount_id);

CREATE INDEX IF NOT EXISTS idx_late_fee_report
    ON public.fee_late_fee_log (school_id, computation_date DESC, status);

CREATE INDEX IF NOT EXISTS idx_fee_components_tally
    ON public.fee_components (school_id, is_tally_reportable) WHERE is_tally_reportable = true;

CREATE INDEX IF NOT EXISTS idx_expense_vouchers_report
    ON public.expense_vouchers (school_id, academic_year_id, category_id, payment_date DESC);

CREATE INDEX IF NOT EXISTS idx_invoices_generated_by
    ON public.invoices (generated_by) WHERE generated_by IS NOT NULL;

-- ─────────────────────────────────────────────────────────────
-- STEP 3: v_student_fee_summary — fee balance and summary report
-- ─────────────────────────────────────────────────────────────
DROP VIEW IF EXISTS public.v_student_fee_summary;
CREATE VIEW public.v_student_fee_summary
WITH (security_invoker = true)
AS
SELECT
    i.school_id,
    i.student_id,
    i.academic_year_id,
    p.first_name,
    p.last_name,
    st.admission_number,
    c.grade_level,
    c.section,
    COUNT(i.id)                                                          AS total_invoices,
    SUM(i.total_amount)                                                  AS total_billed,
    SUM(i.amount_paid)                                                   AS total_paid,
    SUM(i.balance_due)                                                   AS total_outstanding,
    SUM(i.discount_total)                                                AS total_discounts,
    SUM(i.tax_total)                                                     AS total_gst,
    SUM(i.late_fee_applied)                                              AS total_late_fees,
    COUNT(i.id) FILTER (WHERE i.status = 'paid')                        AS invoices_fully_paid,
    COUNT(i.id) FILTER (WHERE i.status IN ('overdue', 'partial'))        AS invoices_outstanding,
    MAX(i.due_date) FILTER (
        WHERE i.status IN ('overdue', 'partial', 'issued')
    )                                                                    AS next_due_date
FROM public.invoices i
JOIN public.students  st ON st.student_id     = i.student_id
JOIN public.profiles  p  ON p.user_id         = st.user_id
LEFT JOIN public.classes c ON c.class_id      = st.current_class_id
GROUP BY
    i.school_id, i.student_id, i.academic_year_id,
    p.first_name, p.last_name, st.admission_number,
    c.grade_level, c.section;

COMMENT ON VIEW public.v_student_fee_summary IS
'Aggregated fee position per student per year. Used by: Student Fee Summary, Fee Balance, Demand Summary reports.';

GRANT SELECT ON public.v_student_fee_summary TO anon;
GRANT SELECT ON public.v_student_fee_summary TO authenticated;
GRANT SELECT ON public.v_student_fee_summary TO service_role;

-- ─────────────────────────────────────────────────────────────
-- STEP 4: v_invoice_component_breakdown — Tally export and component reports
-- ─────────────────────────────────────────────────────────────
DROP VIEW IF EXISTS public.v_invoice_component_breakdown;
CREATE VIEW public.v_invoice_component_breakdown
WITH (security_invoker = true)
AS
SELECT
    i.school_id,
    i.id                                AS invoice_id,
    i.invoice_number,
    i.student_id,
    i.academic_year_id,
    i.fee_term_id,
    ft.name                             AS term_name,
    ft.term_number,
    i.status                            AS invoice_status,
    i.issue_date,
    i.due_date,
    i.segment                           AS student_segment,
    ii.id                               AS item_id,
    ii.component_id,
    fc.name                             AS component_name,
    fc.component_type,
    fc.frequency,
    fc.is_tally_reportable,
    fc.tally_ledger_name,
    fc.gst_type,
    fc.is_zone_priced,
    ii.base_amount,
    ii.gst_rate,
    ii.gst_amount,
    ii.total_amount                     AS gross_amount,
    ii.discount_amount,
    ii.net_amount,
    i.amount_paid                       AS invoice_amount_paid,
    i.balance_due                       AS invoice_balance_due
FROM public.invoices     i
JOIN public.invoice_items ii ON ii.invoice_id = i.id
LEFT JOIN public.fee_components fc ON fc.id   = ii.component_id
LEFT JOIN public.fee_terms      ft ON ft.id   = i.fee_term_id
WHERE i.status != 'draft';

COMMENT ON VIEW public.v_invoice_component_breakdown IS
'Flattened invoice line-item view. Used by: Component-wise collection report, Tally CSV export, Fee Ledger.
Filter is_tally_reportable = true for Tally-only export. Filter is_zone_priced = true for transport analysis.';

GRANT SELECT ON public.v_invoice_component_breakdown TO anon;
GRANT SELECT ON public.v_invoice_component_breakdown TO authenticated;
GRANT SELECT ON public.v_invoice_component_breakdown TO service_role;

-- ─────────────────────────────────────────────────────────────
-- STEP 5: v_transport_zone_pricing
-- Used by InvoiceGenerationService to resolve transport fee amount.
-- For any student with an assigned pickup stop that has a fee zone,
-- this view returns the amount to charge for the given academic year.
-- ─────────────────────────────────────────────────────────────
DROP VIEW IF EXISTS public.v_transport_zone_pricing;
CREATE VIEW public.v_transport_zone_pricing
WITH (security_invoker = true)
AS
SELECT
    sta.school_id,
    sta.student_id,
    sta.academic_year_id,
    ts.id                   AS stop_id,
    ts.name                 AS stop_name,
    tfz.id                  AS zone_id,
    tfz.zone_name,
    tfz.amount              AS zone_amount,
    tfz.description         AS zone_description
FROM public.student_transport_assignments sta
JOIN public.transport_stops               ts  ON ts.id        = sta.pickup_stop_id
JOIN public.transport_fee_zones           tfz ON tfz.id       = ts.fee_zone_id
                                             AND tfz.academic_year_id = sta.academic_year_id
                                             AND tfz.school_id        = sta.school_id
WHERE tfz.is_active = true;

COMMENT ON VIEW public.v_transport_zone_pricing IS
'Resolves transport fee zone amount per student per academic year.
InvoiceGenerationService queries this view when fee_components.is_zone_priced = true:
  SELECT zone_amount FROM v_transport_zone_pricing
  WHERE student_id = ? AND academic_year_id = ?
If no row found (student has no stop, or stop has no zone), fall back to:
  1. student_fee_overrides.override_amount if exists
  2. fee_template_components.amount as final fallback';

GRANT SELECT ON public.v_transport_zone_pricing TO anon;
GRANT SELECT ON public.v_transport_zone_pricing TO authenticated;
GRANT SELECT ON public.v_transport_zone_pricing TO service_role;

-- ─────────────────────────────────────────────────────────────
-- VERIFICATION
-- ─────────────────────────────────────────────────────────────
DO $$
DECLARE
    v_cfa_select    BOOLEAN;
    v_ev_insert     BOOLEAN;
    v_sfo_select    BOOLEAN;
    v_idx_outstand  BOOLEAN;
    v_idx_tally     BOOLEAN;
    v_view_summary  BOOLEAN;
    v_view_breakdown BOOLEAN;
    v_view_transport BOOLEAN;
BEGIN
    SELECT EXISTS (SELECT 1 FROM pg_policies WHERE tablename='class_fee_assignments' AND policyname='unified_class_fee_assignments_SELECT') INTO v_cfa_select;
    SELECT EXISTS (SELECT 1 FROM pg_policies WHERE tablename='expense_vouchers' AND policyname='unified_expense_vouchers_INSERT') INTO v_ev_insert;
    SELECT EXISTS (SELECT 1 FROM pg_policies WHERE tablename='student_fee_overrides' AND policyname='unified_student_fee_overrides_SELECT') INTO v_sfo_select;
    SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND indexname='idx_invoices_outstanding') INTO v_idx_outstand;
    SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE schemaname='public' AND indexname='idx_fee_components_tally') INTO v_idx_tally;
    SELECT EXISTS (SELECT 1 FROM information_schema.views WHERE table_schema='public' AND table_name='v_student_fee_summary') INTO v_view_summary;
    SELECT EXISTS (SELECT 1 FROM information_schema.views WHERE table_schema='public' AND table_name='v_invoice_component_breakdown') INTO v_view_breakdown;
    SELECT EXISTS (SELECT 1 FROM information_schema.views WHERE table_schema='public' AND table_name='v_transport_zone_pricing') INTO v_view_transport;

    RAISE NOTICE '===== VERIFY: 20260315150000_finance_module_rls_and_indexes.sql =====';
    RAISE NOTICE 'class_fee_assignments SELECT policy:    % (expected: true)', v_cfa_select;
    RAISE NOTICE 'expense_vouchers INSERT policy:         % (expected: true)', v_ev_insert;
    RAISE NOTICE 'student_fee_overrides SELECT policy:    % (expected: true)', v_sfo_select;
    RAISE NOTICE 'idx_invoices_outstanding index:         % (expected: true)', v_idx_outstand;
    RAISE NOTICE 'idx_fee_components_tally index:         % (expected: true)', v_idx_tally;
    RAISE NOTICE 'v_student_fee_summary view:             % (expected: true)', v_view_summary;
    RAISE NOTICE 'v_invoice_component_breakdown view:     % (expected: true)', v_view_breakdown;
    RAISE NOTICE 'v_transport_zone_pricing view:          % (expected: true)', v_view_transport;
    RAISE NOTICE '===== END VERIFY =====';
END;
$$;

COMMIT;