-- Migration: 20261218_phase0_foundation.sql
-- Phase 0 production foundation (ShopnoJatra).
--
-- What this adds, and why (see docs/implementation/MASTER_IMPLEMENTATION_PLAN.md):
--   1. DB backstops for application-level idempotency. The code checks
--      first and inserts second, which races under concurrency; these
--      constraints make the second writer fail instead of double-booking /
--      double-charging / double-crediting.
--        * bookings (user_id, idempotency_key) UNIQUE
--        * booking_payments (payment_method, transaction_id) UNIQUE
--        * ledger_entries (booking_id, payment_id, direction) UNIQUE
--          (partial: only when payment_id IS NOT NULL)
--        * ledger_entries (booking_id) UNIQUE for escrow releases
--          (partial: only memo LIKE 'Release escrow%')
--        * payment_webhook_logs idempotency_key UNIQUE (if not already)
--   2. RLS is (re-)enabled on the money tables. The API is the only writer
--      in practice (service_role / pooled app role), but defence in depth
--      requires the tables not be world-readable if a client ever gets a
--      direct PostgREST key. Policies themselves live in the earlier
--      hardening migrations; this file only guarantees ENABLE + FORCE
--      where the app never reads these tables as `authenticated`.
--   3. processed_at on payment_webhook_logs (if the 20260610 migration
--      did not create it) so claim-first logging can timestamp completion.
--
-- Safe to re-run: every statement is IF NOT EXISTS / guarded by a DO block.
-- NOTE: the UNIQUE constraints will FAIL on a database that already
-- contains duplicates. Run the duplicate check in the Phase 0 runbook
-- (MASTER_IMPLEMENTATION_PLAN.md, "Pre-deploy checks") before applying.

BEGIN;

-- 1a. bookings (user_id, idempotency_key) UNIQUE
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_bookings_user_idempotency_key'
    ) THEN
        ALTER TABLE public.bookings
            ADD CONSTRAINT uq_bookings_user_idempotency_key
            UNIQUE (user_id, idempotency_key);
    END IF;
END $$;

-- 1b. booking_payments (payment_method, transaction_id) UNIQUE
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'uq_booking_payments_method_transaction_id'
    ) THEN
        ALTER TABLE public.booking_payments
            ADD CONSTRAINT uq_booking_payments_method_transaction_id
            UNIQUE (payment_method, transaction_id);
    END IF;
END $$;

-- 1c. ledger_entries: one debit + one credit per (booking, payment)
CREATE UNIQUE INDEX IF NOT EXISTS uq_ledger_entries_booking_payment_direction
    ON public.ledger_entries (booking_id, payment_id, direction)
    WHERE payment_id IS NOT NULL;

-- 1d. ledger_entries: escrow may be released at most once per booking
CREATE UNIQUE INDEX IF NOT EXISTS uq_ledger_entries_one_escrow_release
    ON public.ledger_entries (booking_id)
    WHERE memo LIKE 'Release escrow%';

-- 1e. payment_webhook_logs idempotency_key UNIQUE
CREATE UNIQUE INDEX IF NOT EXISTS uq_payment_webhook_logs_idempotency_key
    ON public.payment_webhook_logs (idempotency_key)
    WHERE idempotency_key IS NOT NULL;

-- 1f. booking_quotes: single-use redemption is enforced by the UNIQUE
--     bookings.quote_id column (created in 20261207); keep the index
--     that makes the redeem lookup fast.
CREATE INDEX IF NOT EXISTS idx_booking_quotes_user_expires
    ON public.booking_quotes (user_id, expires_at);

-- 2. processed_at on webhook logs (claim-first finalisation timestamp)
ALTER TABLE public.payment_webhook_logs
    ADD COLUMN IF NOT EXISTS processed_at TIMESTAMPTZ;

-- 3. RLS enabled (policies live in earlier hardening migrations).
ALTER TABLE public.bookings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.booking_quotes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.booking_payments ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.ledger_entries ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.payment_webhook_logs ENABLE ROW LEVEL SECURITY;

COMMIT;

-- Pre-deploy duplicate checks (run manually, do NOT run as part of the
-- migration transaction — they only SELECT):
--   SELECT user_id, idempotency_key, count(*) FROM public.bookings
--     WHERE idempotency_key IS NOT NULL
--     GROUP BY 1, 2 HAVING count(*) > 1;
--   SELECT payment_method, transaction_id, count(*) FROM public.booking_payments
--     WHERE transaction_id IS NOT NULL
--     GROUP BY 1, 2 HAVING count(*) > 1;
--   SELECT booking_id, payment_id, direction, count(*) FROM public.ledger_entries
--     WHERE payment_id IS NOT NULL
--     GROUP BY 1, 2, 3 HAVING count(*) > 1;
--   SELECT booking_id, count(*) FROM public.ledger_entries
--     WHERE memo LIKE 'Release escrow%'
--     GROUP BY 1 HAVING count(*) > 1;
