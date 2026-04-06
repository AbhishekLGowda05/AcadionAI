-- ============================================================================
-- Migration: Gap 11 — GST-Compliant Invoice Format
-- File:      20260327_003_add_gst_columns_to_invoice_items.sql
-- Run in:    Supabase SQL Editor
-- Safe:      Uses ADD COLUMN IF NOT EXISTS. Re-runnable.
-- ============================================================================
--
-- What this migration does
-- ------------------------
-- Adds 5 columns to invoice_items for GST compliance:
--
--   hsn_sac_code    VARCHAR(20)   — snapshot from fee_components.hsn_sac_code
--   gst_type        VARCHAR(20)   — 'none'|'cgst_sgst'|'igst' snapshot
--   cgst_amount     NUMERIC(12,2) — CGST half (set when gst_type=cgst_sgst)
--   sgst_amount     NUMERIC(12,2) — SGST half (set when gst_type=cgst_sgst)
--   igst_amount     NUMERIC(12,2) — IGST full (set when gst_type=igst)
--
-- Background
-- ----------
-- Schools registered under GST (typically for hostel/transport fees) must
-- issue a valid Tax Invoice showing:
--   - School's GSTIN and registered name (from schools.configuration JSONB)
--   - HSN/SAC code per line item
--   - CGST + SGST split for intra-state (or IGST for inter-state)
--   - Place of supply
--
-- CGST/SGST split rule:
--   When gst_type = 'cgst_sgst':
--     cgst_amount = gst_amount / 2
--     sgst_amount = gst_amount / 2
--   When gst_type = 'igst':
--     igst_amount = gst_amount
--   When gst_type = 'none':
--     all three = 0.00
--
-- These columns are snapshots populated at invoice generation time.
-- They reflect the GST classification at the moment of billing and do not
-- change if fee_components.gst_type is later updated.
--
-- GSTIN / PAN / place_of_supply:
--   Stored in schools.configuration JSONB (already exists).
--   Keys: 'gstin', 'pan', 'gst_registered_name', 'place_of_supply'
--   No migration needed for schools table.
-- ============================================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────────────────────
-- 1. hsn_sac_code — snapshot from fee_components
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE public.invoice_items
    ADD COLUMN IF NOT EXISTS hsn_sac_code
        VARCHAR(20) NULL;

COMMENT ON COLUMN public.invoice_items.hsn_sac_code IS
    'Snapshot of fee_components.hsn_sac_code at invoice generation time. '
    'HSN = Harmonized System of Nomenclature (goods). '
    'SAC = Services Accounting Code (services). '
    'Required for GST-compliant Tax Invoice. NULL for non-GST components.';

-- ─────────────────────────────────────────────────────────────────────────────
-- 2. gst_type — snapshot (none|cgst_sgst|igst)
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE public.invoice_items
    ADD COLUMN IF NOT EXISTS gst_type
        VARCHAR(20) NULL;

COMMENT ON COLUMN public.invoice_items.gst_type IS
    'Snapshot of fee_component GST classification at generation time. '
    '''none'' = GST exempt (standard for tuition). '
    '''cgst_sgst'' = intra-state (CGST + SGST at half-rate each). '
    '''igst'' = inter-state (single IGST at full rate).';

-- ─────────────────────────────────────────────────────────────────────────────
-- 3. cgst_amount — CGST half (intra-state only)
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE public.invoice_items
    ADD COLUMN IF NOT EXISTS cgst_amount
        NUMERIC(12, 2) NULL;

COMMENT ON COLUMN public.invoice_items.cgst_amount IS
    'Central GST = gst_amount / 2 when gst_type = cgst_sgst. '
    'NULL or 0 for igst and none types.';

-- ─────────────────────────────────────────────────────────────────────────────
-- 4. sgst_amount — SGST half (intra-state only)
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE public.invoice_items
    ADD COLUMN IF NOT EXISTS sgst_amount
        NUMERIC(12, 2) NULL;

COMMENT ON COLUMN public.invoice_items.sgst_amount IS
    'State GST = gst_amount / 2 when gst_type = cgst_sgst. '
    'NULL or 0 for igst and none types.';

-- ─────────────────────────────────────────────────────────────────────────────
-- 5. igst_amount — IGST full rate (inter-state only)
-- ─────────────────────────────────────────────────────────────────────────────
ALTER TABLE public.invoice_items
    ADD COLUMN IF NOT EXISTS igst_amount
        NUMERIC(12, 2) NULL;

COMMENT ON COLUMN public.invoice_items.igst_amount IS
    'Integrated GST = gst_amount when gst_type = igst. '
    'NULL or 0 for cgst_sgst and none types.';

-- ─────────────────────────────────────────────────────────────────────────────
-- Constraints
-- ─────────────────────────────────────────────────────────────────────────────

ALTER TABLE public.invoice_items
    DROP CONSTRAINT IF EXISTS ck_invoice_items_gst_type;

ALTER TABLE public.invoice_items
    ADD CONSTRAINT ck_invoice_items_gst_type
    CHECK (
        gst_type IS NULL
        OR gst_type IN ('none', 'cgst_sgst', 'igst')
    );

-- ─────────────────────────────────────────────────────────────────────────────
-- Index for GST report queries
-- ─────────────────────────────────────────────────────────────────────────────
CREATE INDEX IF NOT EXISTS ix_invoice_items_gst_type
    ON public.invoice_items (gst_type)
    WHERE gst_type IS NOT NULL AND gst_type != 'none';

COMMIT;