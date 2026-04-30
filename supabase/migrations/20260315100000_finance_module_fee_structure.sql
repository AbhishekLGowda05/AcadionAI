-- ============================================================
-- Migration: Finance Module — Fee Structure Foundation (v2)
-- File:      20260315100000_finance_module_fee_structure.sql
-- Created:   2026-03-15
--
-- DEPENDS ON: 20260315090000_finance_module_enums.sql
--
-- CHANGES FROM v1:
--   - All VARCHAR+CHECK constraints replaced with ENUM types
--   - class_fee_assignments.segment uses public.class_fee_segment
--   - fee_components.frequency uses public.fee_component_frequency
--   - fee_components.gst_type uses public.fee_gst_type
--
-- WHAT THIS DOES:
--   1. Adds school_code to schools (invoice number prefix)
--   2. Extends fee_components with GST, frequency, Tally fields
--   3. Extends fee_template_components with term scoping
--   4. Creates class_fee_assignments (replaces broken 1:1 class_fee_structure)
--   5. Migrates existing class_fee_structure data
--   6. Deprecates class_fee_structure via comment
--
-- SAFE TO RE-RUN: Yes
-- TRANSACTION:    Yes
-- ============================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────
-- STEP 1: Add school_code to schools
-- ─────────────────────────────────────────────────────────────
ALTER TABLE public.schools
    ADD COLUMN IF NOT EXISTS school_code VARCHAR(10);

UPDATE public.schools
SET school_code = UPPER(
    SUBSTRING(
        REGEXP_REPLACE(
            ARRAY_TO_STRING(
                ARRAY(
                    SELECT SUBSTRING(word, 1, 1)
                    FROM UNNEST(STRING_TO_ARRAY(TRIM(name), ' ')) AS word
                    WHERE LENGTH(TRIM(word)) > 0
                ), ''
            ),
            '[^A-Za-z]', '', 'g'
        ),
        1, 6
    )
)
WHERE school_code IS NULL;

-- Handle collisions: append school_id suffix
UPDATE public.schools s1
SET school_code = school_code || s1.school_id::TEXT
WHERE EXISTS (
    SELECT 1 FROM public.schools s2
    WHERE s2.school_code = s1.school_code
      AND s2.school_id   < s1.school_id
);

ALTER TABLE public.schools
    ALTER COLUMN school_code SET NOT NULL;

DROP INDEX IF EXISTS public.uq_schools_school_code;
CREATE UNIQUE INDEX IF NOT EXISTS uq_schools_school_code ON public.schools (school_code);

COMMENT ON COLUMN public.schools.school_code IS
'Short uppercase code used as invoice number prefix. e.g. DPS, BS, RMS. Unique across all schools.
Auto-derived from school name on migration; editable by super_admin thereafter.';

-- ─────────────────────────────────────────────────────────────
-- STEP 2: Extend fee_components — ENUMs for frequency and gst_type
-- ─────────────────────────────────────────────────────────────
ALTER TABLE public.fee_components
    ADD COLUMN IF NOT EXISTS gst_rate            NUMERIC(5,2)                      NOT NULL DEFAULT 0.00,
    ADD COLUMN IF NOT EXISTS gst_type            public.fee_gst_type               NOT NULL DEFAULT 'none',
    ADD COLUMN IF NOT EXISTS frequency           public.fee_component_frequency    NOT NULL DEFAULT 'per_term',
    ADD COLUMN IF NOT EXISTS is_tally_reportable BOOLEAN                           NOT NULL DEFAULT true,
    ADD COLUMN IF NOT EXISTS tally_ledger_name   VARCHAR(100),
    ADD COLUMN IF NOT EXISTS display_order       INTEGER                           NOT NULL DEFAULT 0,
    -- Transport zone pricing flag.
    -- When true, invoice generation resolves this component's amount
    -- from the student's assigned transport stop → fee zone → zone amount,
    -- instead of the template's fixed amount.
    ADD COLUMN IF NOT EXISTS is_zone_priced      BOOLEAN                           NOT NULL DEFAULT false;

ALTER TABLE public.fee_components
    DROP CONSTRAINT IF EXISTS fee_components_gst_rate_check;
ALTER TABLE public.fee_components
    ADD CONSTRAINT fee_components_gst_rate_check
    CHECK (gst_rate >= 0.00 AND gst_rate <= 28.00);

COMMENT ON COLUMN public.fee_components.gst_rate IS
'GST percentage. 0.00 = exempt. 5.00/12.00/18.00 = standard taxable rates. Max 28.00.';
COMMENT ON COLUMN public.fee_components.gst_type IS
'none = GST exempt. cgst_sgst = intra-state. igst = inter-state.';
COMMENT ON COLUMN public.fee_components.frequency IS
'per_term = billed every term. annual = billed in term 1 only. one_time = billed once ever per student.';
COMMENT ON COLUMN public.fee_components.is_tally_reportable IS
'false = excluded from Tally CSV/XML exports. Use for off-books components (internal book/uniform sales).';
COMMENT ON COLUMN public.fee_components.is_zone_priced IS
'true = invoice generation resolves amount from student transport stop → fee zone.
Only applicable for transport-type components. Template amount is ignored when true.';

-- ─────────────────────────────────────────────────────────────
-- STEP 3: Extend fee_template_components
-- ─────────────────────────────────────────────────────────────
ALTER TABLE public.fee_template_components
    ADD COLUMN IF NOT EXISTS gst_rate_override  NUMERIC(5,2)  DEFAULT NULL,
    ADD COLUMN IF NOT EXISTS is_tax_inclusive    BOOLEAN       NOT NULL DEFAULT false,
    ADD COLUMN IF NOT EXISTS applicable_terms    INTEGER[]     DEFAULT NULL,
    ADD COLUMN IF NOT EXISTS display_order       INTEGER       NOT NULL DEFAULT 0;

COMMENT ON COLUMN public.fee_template_components.applicable_terms IS
'Array of fee_terms.id values this component applies to. NULL = all terms.
For annual components (uniform, books): set to [<term_1_id>] so they only appear in term 1 invoice.';
COMMENT ON COLUMN public.fee_template_components.gst_rate_override IS
'Overrides component-level gst_rate for this template specifically. NULL = use component default.';

-- ─────────────────────────────────────────────────────────────
-- STEP 4: Create class_fee_assignments using ENUM for segment
-- ─────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.class_fee_assignments (
    id               SERIAL                      PRIMARY KEY,
    school_id        INTEGER                     NOT NULL
                     REFERENCES public.schools(school_id) ON DELETE CASCADE,
    class_id         INTEGER                     NOT NULL
                     REFERENCES public.classes(class_id) ON DELETE CASCADE,
    template_id      INTEGER                     NOT NULL
                     REFERENCES public.fee_templates(id) ON DELETE RESTRICT,
    academic_year_id INTEGER                     NOT NULL
                     REFERENCES public.academic_years(id) ON DELETE CASCADE,
    segment          public.class_fee_segment    NOT NULL DEFAULT 'all',
    is_active        BOOLEAN                     NOT NULL DEFAULT true,
    created_by       UUID                        REFERENCES public.profiles(user_id),
    created_at       TIMESTAMPTZ                 NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ                 NOT NULL DEFAULT NOW(),

    CONSTRAINT uq_class_fee_assignment
        UNIQUE (class_id, segment, academic_year_id)
);

COMMENT ON TABLE public.class_fee_assignments IS
'Maps fee templates to classes with segment-based differentiation (boys/girls/hosteller etc.).
Replaces class_fee_structure which had a broken UNIQUE(class_id) preventing boys/girls split.
Resolution order: specific segment (boys/girls) > ''all''. If no match found, skip student with warning.';

CREATE INDEX IF NOT EXISTS idx_class_fee_assignments_class_year
    ON public.class_fee_assignments (class_id, academic_year_id)
    WHERE is_active = true;

CREATE INDEX IF NOT EXISTS idx_class_fee_assignments_school
    ON public.class_fee_assignments (school_id, academic_year_id);

-- updated_at auto-trigger
CREATE OR REPLACE FUNCTION public.set_updated_at_class_fee_assignments()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN NEW.updated_at = NOW(); RETURN NEW; END;
$$;

DROP TRIGGER IF EXISTS trg_class_fee_assignments_updated_at ON public.class_fee_assignments;
CREATE TRIGGER trg_class_fee_assignments_updated_at
    BEFORE UPDATE ON public.class_fee_assignments
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at_class_fee_assignments();

DROP TRIGGER IF EXISTS audit_class_fee_assignments_trigger ON public.class_fee_assignments;
CREATE TRIGGER audit_class_fee_assignments_trigger
    AFTER INSERT OR UPDATE OR DELETE ON public.class_fee_assignments
    FOR EACH ROW EXECUTE FUNCTION public.audit_trigger();

ALTER TABLE public.class_fee_assignments ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "iso_class_fee_assignments" ON public.class_fee_assignments;
CREATE POLICY "iso_class_fee_assignments" ON public.class_fee_assignments
    USING (
        school_id IN (SELECT school_id FROM public.profiles WHERE user_id = auth.uid())
        OR EXISTS (SELECT 1 FROM public.schools WHERE created_by = auth.uid())
    );

GRANT ALL ON TABLE  public.class_fee_assignments TO anon;
GRANT ALL ON TABLE  public.class_fee_assignments TO authenticated;
GRANT ALL ON TABLE  public.class_fee_assignments TO service_role;
GRANT USAGE, SELECT ON SEQUENCE public.class_fee_assignments_id_seq TO anon;
GRANT USAGE, SELECT ON SEQUENCE public.class_fee_assignments_id_seq TO authenticated;
GRANT USAGE, SELECT ON SEQUENCE public.class_fee_assignments_id_seq TO service_role;

-- ─────────────────────────────────────────────────────────────
-- STEP 5: Migrate class_fee_structure → class_fee_assignments
-- ─────────────────────────────────────────────────────────────
INSERT INTO public.class_fee_assignments (
    school_id, class_id, template_id, academic_year_id, segment, is_active, created_at
)
SELECT
    c.school_id,
    cfs.class_id,
    cfs.template_id,
    ft.academic_year_id,
    'all'::public.class_fee_segment,
    true,
    NOW()
FROM public.class_fee_structure cfs
JOIN public.classes       c  ON c.class_id  = cfs.class_id
JOIN public.fee_templates ft ON ft.id        = cfs.template_id
ON CONFLICT (class_id, segment, academic_year_id) DO NOTHING;

-- ─────────────────────────────────────────────────────────────
-- STEP 6: Deprecate class_fee_structure
-- ─────────────────────────────────────────────────────────────
COMMENT ON TABLE public.class_fee_structure IS
'DEPRECATED 2026-03-15. Replaced by class_fee_assignments which supports segment-based
multi-template per class (boys/girls/hosteller). Kept for backward compatibility.
Will be dropped after backend fully migrates to class_fee_assignments.';

-- ─────────────────────────────────────────────────────────────
-- VERIFICATION
-- ─────────────────────────────────────────────────────────────
DO $$
DECLARE
    v_school_code  BOOLEAN;
    v_gst_type     TEXT;
    v_frequency    TEXT;
    v_zone_priced  BOOLEAN;
    v_new_table    BOOLEAN;
    v_segment_type TEXT;
    v_migrated     INTEGER;
BEGIN
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='schools' AND column_name='school_code') INTO v_school_code;
    SELECT data_type FROM information_schema.columns WHERE table_schema='public' AND table_name='fee_components' AND column_name='gst_type' INTO v_gst_type;
    SELECT data_type FROM information_schema.columns WHERE table_schema='public' AND table_name='fee_components' AND column_name='frequency' INTO v_frequency;
    SELECT EXISTS (SELECT 1 FROM information_schema.columns WHERE table_schema='public' AND table_name='fee_components' AND column_name='is_zone_priced') INTO v_zone_priced;
    SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_schema='public' AND table_name='class_fee_assignments') INTO v_new_table;
    SELECT data_type FROM information_schema.columns WHERE table_schema='public' AND table_name='class_fee_assignments' AND column_name='segment' INTO v_segment_type;
    SELECT COUNT(*) FROM public.class_fee_assignments INTO v_migrated;

    RAISE NOTICE '===== VERIFY: 20260315100000_finance_module_fee_structure.sql =====';
    RAISE NOTICE 'schools.school_code exists:                      % (expected: true)',     v_school_code;
    RAISE NOTICE 'fee_components.gst_type data_type:               % (expected: USER-DEFINED)', v_gst_type;
    RAISE NOTICE 'fee_components.frequency data_type:              % (expected: USER-DEFINED)', v_frequency;
    RAISE NOTICE 'fee_components.is_zone_priced exists:            % (expected: true)',     v_zone_priced;
    RAISE NOTICE 'class_fee_assignments table exists:              % (expected: true)',     v_new_table;
    RAISE NOTICE 'class_fee_assignments.segment data_type:         % (expected: USER-DEFINED)', v_segment_type;
    RAISE NOTICE 'Rows migrated from class_fee_structure:          %',                     v_migrated;
    RAISE NOTICE '===== END VERIFY =====';
END;
$$;

COMMIT;