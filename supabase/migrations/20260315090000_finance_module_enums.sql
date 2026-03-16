-- ============================================================
-- Migration: Finance Module — ENUM Type Definitions
-- File:      20260315090000_finance_module_enums.sql
-- Created:   2026-03-15
--
-- RUN THIS FIRST — before all other 20260315* finance migrations.
--
-- Creates all PostgreSQL ENUM types used across the finance module.
-- Using ENUMs instead of VARCHAR+CHECK gives:
--   - DB-level type safety (invalid values rejected at the wire)
--   - Self-documenting schema
--   - Slightly better storage (4 bytes vs variable)
--   - Cleaner pg_dump / introspection output
--
-- IMPORTANT: PostgreSQL ENUMs are easy to add values to
-- (ALTER TYPE ... ADD VALUE) but hard to remove values or
-- reorder them. Only put values here that are confirmed stable.
-- Use ALTER TYPE ... ADD VALUE in a future migration for additions.
--
-- SAFE TO RE-RUN: Yes — all CREATE TYPE use DO $$ blocks with
--                 existence checks to avoid "already exists" errors
-- TRANSACTION:    Partial — ENUMs cannot be created inside a
--                 transaction block in PostgreSQL. Each CREATE TYPE
--                 is its own implicit transaction.
-- ============================================================

-- ─────────────────────────────────────────────────────────────
-- fee_component_frequency
-- How often a fee component is billed per academic year.
-- ─────────────────────────────────────────────────────────────
DO $$ BEGIN
    CREATE TYPE public.fee_component_frequency AS ENUM (
        'per_term',   -- charged every billing term (e.g. tuition fee)
        'annual',     -- charged once per year, in term 1 only (e.g. uniform, admission)
        'one_time'    -- charged once ever per student (e.g. registration fee)
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;
COMMENT ON TYPE public.fee_component_frequency IS
'Billing frequency for a fee component. per_term = every term, annual = term 1 only, one_time = once ever.';

-- ─────────────────────────────────────────────────────────────
-- fee_gst_type
-- GST treatment for a fee component under Indian GST law.
-- ─────────────────────────────────────────────────────────────
DO $$ BEGIN
    CREATE TYPE public.fee_gst_type AS ENUM (
        'none',       -- GST exempt (e.g. tuition under Notification 12/2017)
        'cgst_sgst',  -- intra-state supply: CGST + SGST split equally
        'igst'        -- inter-state supply: IGST applied
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;
COMMENT ON TYPE public.fee_gst_type IS
'GST type for a fee component. none = exempt. cgst_sgst = intra-state. igst = inter-state.';

-- ─────────────────────────────────────────────────────────────
-- fee_payment_mode
-- How a school collects fees from parents.
-- ─────────────────────────────────────────────────────────────
DO $$ BEGIN
    CREATE TYPE public.fee_payment_mode AS ENUM (
        'term_based',      -- fees due on specific term due dates
        'annual_upfront',  -- full year due in one shot at start of year
        'flexible'         -- no strict due dates; parent pays any time
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- ─────────────────────────────────────────────────────────────
-- fee_late_fee_type
-- How late fees are calculated when payment is overdue.
-- ─────────────────────────────────────────────────────────────
DO $$ BEGIN
    CREATE TYPE public.fee_late_fee_type AS ENUM (
        'flat_per_day',   -- fixed rupee amount × number of days overdue
        'pct_per_month',  -- percentage of outstanding balance per month
        'none'            -- school does not charge late fees
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- ─────────────────────────────────────────────────────────────
-- fee_partial_allocation_method
-- How partial payments are distributed across invoice components.
-- ─────────────────────────────────────────────────────────────
DO $$ BEGIN
    CREATE TYPE public.fee_partial_allocation_method AS ENUM (
        'school_choice',  -- accountant manually chooses which component gets the payment
        'fifo_priority',  -- fills components in display_order sequence (tuition first)
        'pro_rata'        -- distributes proportionally across all outstanding components
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- ─────────────────────────────────────────────────────────────
-- fee_override_type
-- What kind of per-student fee override is being applied.
-- ─────────────────────────────────────────────────────────────
DO $$ BEGIN
    CREATE TYPE public.fee_override_type AS ENUM (
        'remove',          -- exclude this component entirely from the student's invoices
        'amount_override'  -- charge a custom amount instead of the template amount
                           -- (e.g. student gets transport at ₹800 instead of ₹1200)
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;
COMMENT ON TYPE public.fee_override_type IS
'remove = component excluded from all invoices for this student this year.
amount_override = component billed at a custom amount instead of template default.
Used for transport zone pricing, special concessions, individual negotiated amounts.';

-- ─────────────────────────────────────────────────────────────
-- fee_discount_scope
-- Whether a discount applies to the entire invoice or one component.
-- ─────────────────────────────────────────────────────────────
DO $$ BEGIN
    CREATE TYPE public.fee_discount_scope AS ENUM (
        'template',   -- applied to the total invoice amount
        'component'   -- applied to a specific fee component line only
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- ─────────────────────────────────────────────────────────────
-- class_fee_segment
-- Which student segment within a class a fee template applies to.
-- ─────────────────────────────────────────────────────────────
DO $$ BEGIN
    CREATE TYPE public.class_fee_segment AS ENUM (
        'all',          -- applies to every student in the class
        'boys',         -- applies to students with gender = Male
        'girls',        -- applies to students with gender = Female
        'hosteller',    -- applies to boarding students
        'day_scholar',  -- applies to day scholars
        'other'         -- applies to students with gender = Other / Prefer not to say
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;
COMMENT ON TYPE public.class_fee_segment IS
'When resolving a student''s template: specific segment (boys/girls) takes precedence over ''all''.
If no boys/girls template exists, falls back to ''all''. If no ''all'' exists, invoice generation skips the student with a warning.';

-- ─────────────────────────────────────────────────────────────
-- invoice_status_type
-- Full lifecycle states for an invoice.
-- ─────────────────────────────────────────────────────────────
DO $$ BEGIN
    CREATE TYPE public.invoice_status_type AS ENUM (
        'draft',      -- generated but not yet sent to parent
        'issued',     -- sent to parent, awaiting payment
        'partial',    -- partially paid, balance outstanding
        'paid',       -- fully paid
        'overdue',    -- past due date, not fully paid
        'cancelled'   -- cancelled by admin (e.g. student left school)
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- ─────────────────────────────────────────────────────────────
-- payment_channel_type
-- Granular channel for how a payment reached the school.
-- ─────────────────────────────────────────────────────────────
DO $$ BEGIN
    CREATE TYPE public.payment_channel_type AS ENUM (
        'online_razorpay',  -- parent paid via Razorpay link/QR from app
        'cash_at_school',   -- parent paid cash at school counter
        'neft_rtgs',        -- bank transfer recorded by accountant
        'cheque_at_school', -- cheque deposited at school
        'dd_at_school',     -- demand draft deposited at school
        'upi_at_school',    -- UPI payment done at school (manually recorded)
        'card_at_school',   -- debit/credit card swiped at school POS
        'other_offline'     -- any other manually recorded payment
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- ─────────────────────────────────────────────────────────────
-- expense_voucher_status
-- Lifecycle states for a daily expense voucher.
-- ─────────────────────────────────────────────────────────────
DO $$ BEGIN
    CREATE TYPE public.expense_voucher_status AS ENUM (
        'pending',   -- created by accountant, awaiting principal review
        'approved',  -- principal approved
        'rejected'   -- principal rejected (funds may already be disbursed)
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- ─────────────────────────────────────────────────────────────
-- tally_voucher_type
-- Tally voucher classification for export.
-- ─────────────────────────────────────────────────────────────
DO $$ BEGIN
    CREATE TYPE public.tally_voucher_type AS ENUM (
        'receipt',  -- fee collection (Dr: Cash/Bank, Cr: Fee Income)
        'payment',  -- expense payment (Dr: Expense, Cr: Cash/Bank)
        'contra',   -- inter-account transfer (bank ↔ cash)
        'journal'   -- adjustments, discounts, write-offs
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- ─────────────────────────────────────────────────────────────
-- late_fee_log_status
-- State of a computed late fee entry.
-- ─────────────────────────────────────────────────────────────
DO $$ BEGIN
    CREATE TYPE public.late_fee_log_status AS ENUM (
        'pending',  -- computed by cron, not yet reviewed by accountant
        'applied',  -- accountant applied it to the invoice
        'waived'    -- accountant waived it (with reason)
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- ─────────────────────────────────────────────────────────────
-- pdf_template_type
-- What kind of document an invoice_pdf_template generates.
-- ─────────────────────────────────────────────────────────────
DO $$ BEGIN
    CREATE TYPE public.pdf_template_type AS ENUM (
        'invoice',   -- student-facing fee invoice
        'receipt',   -- payment confirmation receipt
        'voucher'    -- expense voucher print with signature lines
    );
EXCEPTION WHEN duplicate_object THEN NULL;
END $$;

-- ─────────────────────────────────────────────────────────────
-- VERIFICATION
-- ─────────────────────────────────────────────────────────────
DO $$
DECLARE
    v_types TEXT[];
    v_name  TEXT;
    v_exists BOOLEAN;
BEGIN
    v_types := ARRAY[
        'fee_component_frequency',
        'fee_gst_type',
        'fee_payment_mode',
        'fee_late_fee_type',
        'fee_partial_allocation_method',
        'fee_override_type',
        'fee_discount_scope',
        'class_fee_segment',
        'invoice_status_type',
        'payment_channel_type',
        'expense_voucher_status',
        'tally_voucher_type',
        'late_fee_log_status',
        'pdf_template_type'
    ];

    RAISE NOTICE '===== VERIFY: 20260315090000_finance_module_enums.sql =====';
    FOREACH v_name IN ARRAY v_types LOOP
        SELECT EXISTS (
            SELECT 1 FROM pg_type
            WHERE typname = v_name AND typnamespace = 'public'::regnamespace
        ) INTO v_exists;
        RAISE NOTICE 'ENUM public.%: % (expected: true)', v_name, v_exists;
    END LOOP;
    RAISE NOTICE '===== END VERIFY =====';
END;
$$;