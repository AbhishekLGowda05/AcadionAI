-- Create table
CREATE TABLE IF NOT EXISTS public.student_credit_ledger (
    id BIGSERIAL PRIMARY KEY,

    school_id INTEGER NOT NULL,
    student_id INTEGER NOT NULL,
    academic_year_id INTEGER NOT NULL,

    entry_type VARCHAR(20) NOT NULL CHECK (entry_type IN ('credit', 'debit')),

    amount NUMERIC(12,2) NOT NULL CHECK (amount > 0),

    reference_invoice_id BIGINT,
    reference_payment_id BIGINT,

    reason VARCHAR(500) NOT NULL,

    created_by UUID,

    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    CONSTRAINT fk_credit_ledger_school
        FOREIGN KEY (school_id)
        REFERENCES schools(school_id)
        ON DELETE CASCADE,

    CONSTRAINT fk_credit_ledger_student
        FOREIGN KEY (student_id)
        REFERENCES students(student_id)
        ON DELETE CASCADE,

    CONSTRAINT fk_credit_ledger_year
        FOREIGN KEY (academic_year_id)
        REFERENCES academic_years(id)
        ON DELETE RESTRICT,

    CONSTRAINT fk_credit_ledger_invoice
        FOREIGN KEY (reference_invoice_id)
        REFERENCES invoices(id)
        ON DELETE SET NULL,

    CONSTRAINT fk_credit_ledger_payment
        FOREIGN KEY (reference_payment_id)
        REFERENCES payments(id)
        ON DELETE SET NULL,

    CONSTRAINT fk_credit_ledger_created_by
        FOREIGN KEY (created_by)
        REFERENCES profiles(user_id)
        ON DELETE SET NULL
);

-- Indexes
CREATE INDEX IF NOT EXISTS ix_credit_ledger_student_school_year
ON public.student_credit_ledger (student_id, school_id, academic_year_id);

CREATE INDEX IF NOT EXISTS ix_credit_ledger_school_year
ON public.student_credit_ledger (school_id, academic_year_id);


CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
   NEW.updated_at = NOW();
   RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS set_updated_at ON public.student_credit_ledger;

CREATE TRIGGER set_updated_at
BEFORE UPDATE ON public.student_credit_ledger
FOR EACH ROW
EXECUTE FUNCTION update_updated_at_column();