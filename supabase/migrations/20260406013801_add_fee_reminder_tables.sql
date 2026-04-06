-- ============================================================================
-- Migration: Gap 12 — Fee Defaulter Automated Communication
-- File:      20260328_001_add_fee_reminder_tables.sql
-- Run in:    Supabase SQL Editor
-- Safe:      Uses IF NOT EXISTS. Re-runnable.
-- ============================================================================
--
-- What this migration creates
-- ----------------------------
-- 1. school_fee_reminder_settings
--    Per-school configuration for automated fee reminder schedule.
--    Controls: which channels, how many days before/after due date,
--    minimum outstanding balance threshold, and whether reminders are active.
--
-- 2. fee_reminder_logs
--    Append-only record of every reminder attempted (success or failure).
--    One row per invoice per reminder event (a student with 3 outstanding
--    invoices gets 3 log rows per reminder run).
--
-- Reminder trigger logic (in FeeReminderCronService):
--    For each school with is_active=TRUE settings:
--      For each outstanding invoice (balance_due >= min_balance_threshold):
--        If today is in days_before OR days_after schedule AND
--        no reminder was sent for this invoice+trigger_type in the last 24h:
--          Send WhatsApp/SMS/email to parent contact
--          Insert fee_reminder_logs row
--
-- Idempotency:
--    The service checks for an existing log row for (invoice_id, trigger_type, sent_date)
--    before sending. The nightly cron can run twice without double-sending.
--
-- Channels:
--    'whatsapp' | 'sms' | 'email' | 'both' (whatsapp + sms)
-- ============================================================================

BEGIN;

-- ─────────────────────────────────────────────────────────────────────────────
-- 1. school_fee_reminder_settings
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.school_fee_reminder_settings (
    id                      BIGSERIAL       PRIMARY KEY,

    school_id               INTEGER         NOT NULL UNIQUE
                                            REFERENCES public.schools(school_id)
                                            ON DELETE CASCADE,

    -- Schedule: days relative to invoice due_date
    -- Positive = days BEFORE due (early reminder)
    -- Zero = on due date
    -- Negative = days AFTER due (overdue reminder)
    days_schedule           INTEGER[]       NOT NULL DEFAULT '{3, 1, 0, -1, -3, -7}',

    -- Channel
    channel                 VARCHAR(20)     NOT NULL DEFAULT 'whatsapp',

    -- Minimum outstanding balance to trigger a reminder (avoid Rs10 reminders)
    min_balance_threshold   NUMERIC(12, 2)  NOT NULL DEFAULT 500.00,

    -- Active flag — can disable reminders school-wide without deleting config
    is_active               BOOLEAN         NOT NULL DEFAULT TRUE,

    -- Academic year scope (NULL = apply to all active years)
    academic_year_id        INTEGER         NULL
                                            REFERENCES public.academic_years(id)
                                            ON DELETE SET NULL,

    -- Audit
    created_by              UUID            NULL
                                            REFERENCES public.profiles(user_id)
                                            ON DELETE SET NULL,
    updated_by              UUID            NULL
                                            REFERENCES public.profiles(user_id)
                                            ON DELETE SET NULL,
    created_at              TIMESTAMPTZ     NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    -- Constraints
    CONSTRAINT ck_reminder_channel
        CHECK (channel IN ('whatsapp', 'sms', 'email', 'both')),
    CONSTRAINT ck_reminder_min_balance
        CHECK (min_balance_threshold >= 0)
);

COMMENT ON TABLE public.school_fee_reminder_settings IS
    'Per-school configuration for automated fee reminder schedule. '
    'One row per school. days_schedule is an array of integers representing '
    'days relative to invoice due_date (positive=before, negative=after).';

-- ─────────────────────────────────────────────────────────────────────────────
-- 2. fee_reminder_logs
-- ─────────────────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS public.fee_reminder_logs (
    id                  BIGSERIAL       PRIMARY KEY,

    school_id           INTEGER         NOT NULL
                                        REFERENCES public.schools(school_id)
                                        ON DELETE CASCADE,
    invoice_id          BIGINT          NOT NULL
                                        REFERENCES public.invoices(id)
                                        ON DELETE CASCADE,
    student_id          INTEGER         NOT NULL
                                        REFERENCES public.students(student_id)
                                        ON DELETE CASCADE,

    -- What triggered this reminder
    -- 'days_before_3', 'due_date', 'days_after_1', etc.
    trigger_type        VARCHAR(50)     NOT NULL,

    -- Channel used
    channel             VARCHAR(20)     NOT NULL,

    -- Delivery details
    status              VARCHAR(20)     NOT NULL DEFAULT 'pending',
    recipient_contact   VARCHAR(100)    NULL,    -- phone/email (masked in response)
    message_id          VARCHAR(255)    NULL,    -- gateway message ID
    error_message       TEXT            NULL,    -- if status = 'failed'

    -- Balance at time of sending (for report)
    balance_due_at_send NUMERIC(12, 2)  NOT NULL,

    -- Date the reminder was for (invoice due_date context)
    sent_date           DATE            NOT NULL DEFAULT CURRENT_DATE,
    sent_at             TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    -- Audit
    created_at          TIMESTAMPTZ     NOT NULL DEFAULT NOW(),

    -- Constraints
    CONSTRAINT ck_reminder_log_status
        CHECK (status IN ('pending', 'sent', 'failed', 'skipped')),
    CONSTRAINT ck_reminder_log_channel
        CHECK (channel IN ('whatsapp', 'sms', 'email', 'both'))
);

COMMENT ON TABLE public.fee_reminder_logs IS
    'Append-only log of every fee reminder sent (or attempted). '
    'Used for: idempotency check (no duplicate sends), '
    'GET /reports/reminder-log, and parent communication audit.';

-- ── Indexes ────────────────────────────────────────────────────────────────

-- Idempotency check: "did we already send this trigger for this invoice today?"
CREATE UNIQUE INDEX IF NOT EXISTS ux_reminder_log_invoice_trigger_date
    ON public.fee_reminder_logs (invoice_id, trigger_type, sent_date);

-- Report: all reminders for a school in a date range
CREATE INDEX IF NOT EXISTS ix_reminder_logs_school_date
    ON public.fee_reminder_logs (school_id, sent_date DESC);

-- Student history
CREATE INDEX IF NOT EXISTS ix_reminder_logs_student
    ON public.fee_reminder_logs (student_id, sent_at DESC);

-- Settings lookup (used by nightly job)
CREATE INDEX IF NOT EXISTS ix_reminder_settings_active
    ON public.school_fee_reminder_settings (is_active)
    WHERE is_active = TRUE;

COMMIT;