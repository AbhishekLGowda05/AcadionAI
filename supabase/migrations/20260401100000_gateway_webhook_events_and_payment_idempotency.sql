-- Webhook deduplication and online payment idempotency under concurrency.
-- Safe to re-run: uses IF NOT EXISTS.

BEGIN;

ALTER TABLE public.gateway_webhook_events
    ADD COLUMN IF NOT EXISTS event_id VARCHAR(255),
    ADD COLUMN IF NOT EXISTS received_at TIMESTAMPTZ DEFAULT NOW(),
    ADD COLUMN IF NOT EXISTS error_detail TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS uq_gateway_webhook_events_gateway_event_id
    ON public.gateway_webhook_events (gateway, event_id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_payments_school_gateway_transaction_id
    ON public.payments (school_id, gateway_transaction_id)
    WHERE gateway_transaction_id IS NOT NULL;

COMMIT;
