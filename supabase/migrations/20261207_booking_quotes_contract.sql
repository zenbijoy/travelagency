-- Migration: 20261207_booking_quotes_contract.sql
-- Description: Server-generated, time-bounded, single-use booking price quotes
--              with exact integer-paisa arithmetic and atomic redemption linkage.

BEGIN;

CREATE TABLE IF NOT EXISTS public.booking_quotes (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL,
  tenant_id UUID REFERENCES public.tenants(id) ON DELETE SET NULL,
  product_type TEXT NOT NULL CHECK (product_type IN ('hotel', 'flight', 'train', 'tour', 'package', 'car')),
  product_id UUID NOT NULL,
  hotel_id UUID,
  product_name TEXT NOT NULL,
  destination_city TEXT NOT NULL,
  origin_city TEXT,
  start_date DATE,
  end_date DATE,
  quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity >= 1),
  nights INTEGER NOT NULL DEFAULT 1 CHECK (nights >= 1),
  unit_price_paisa BIGINT NOT NULL CHECK (unit_price_paisa > 0),
  subtotal_paisa BIGINT NOT NULL CHECK (subtotal_paisa > 0),
  tax_paisa BIGINT NOT NULL CHECK (tax_paisa >= 0),
  service_fee_paisa BIGINT NOT NULL CHECK (service_fee_paisa >= 0),
  total_paisa BIGINT NOT NULL CHECK (total_paisa > 0),
  currency TEXT NOT NULL DEFAULT 'BDT',
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'redeemed', 'expired', 'cancelled')),
  expires_at TIMESTAMPTZ NOT NULL,
  redeemed_at TIMESTAMPTZ,
  redeemed_booking_id UUID,
  created_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now()),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT timezone('utc'::text, now())
);

CREATE INDEX IF NOT EXISTS idx_booking_quotes_user_status ON public.booking_quotes(user_id, status);
CREATE INDEX IF NOT EXISTS idx_booking_quotes_expires_at ON public.booking_quotes(expires_at);

ALTER TABLE IF EXISTS public.bookings
  ADD COLUMN IF NOT EXISTS quote_id UUID UNIQUE REFERENCES public.booking_quotes(id) ON DELETE SET NULL;

ALTER TABLE public.booking_quotes ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Users can view their own booking quotes" ON public.booking_quotes;
CREATE POLICY "Users can view their own booking quotes"
  ON public.booking_quotes
  FOR SELECT
  TO authenticated
  USING (user_id = auth.uid());

DROP POLICY IF EXISTS "Service role manages booking quotes" ON public.booking_quotes;
CREATE POLICY "Service role manages booking quotes"
  ON public.booking_quotes
  FOR ALL
  TO service_role
  USING (true)
  WITH CHECK (true);

COMMIT;
