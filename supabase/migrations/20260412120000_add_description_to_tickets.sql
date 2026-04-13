-- Migration: add description column to tickets
-- Revision ID: 20260412120000
-- Created: 2026-04-12 12:00:00

-- ============================================================
-- UPGRADE
-- ============================================================
ALTER TABLE public.tickets
    ADD COLUMN IF NOT EXISTS description TEXT;

-- ============================================================
-- DOWNGRADE (run manually if you need to roll back)
-- ============================================================
-- ALTER TABLE public.tickets DROP COLUMN IF EXISTS description;