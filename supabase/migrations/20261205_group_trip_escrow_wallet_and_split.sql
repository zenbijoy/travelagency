-- ============================================================================
-- Migration: 20261205_group_trip_escrow_wallet_and_split.sql
-- Module: Friends Group Tour Shared Escrow Wallet, bKash/Nagad Deposits,
--         Direct Hotel & Vehicle Bookings from Shared Fund, and Split-Bill
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. ENHANCE GROUP TRIPS TABLE WITH DESTINATION & TARGET BUDGET
ALTER TABLE public.group_trips
  ADD COLUMN IF NOT EXISTS destination TEXT NOT NULL DEFAULT 'সাজেক ভ্যালি',
  ADD COLUMN IF NOT EXISTS target_budget_paisa BIGINT NOT NULL DEFAULT 0 CHECK (target_budget_paisa >= 0),
  ADD COLUMN IF NOT EXISTS invite_code TEXT,
  ADD COLUMN IF NOT EXISTS status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'completed', 'cancelled', 'archived'));

CREATE INDEX IF NOT EXISTS idx_group_trips_destination ON public.group_trips(destination);
CREATE INDEX IF NOT EXISTS idx_group_trips_invite_code ON public.group_trips(invite_code);

-- 2. GROUP TRIP ESCROW WALLETS TABLE (ZERO-FLOAT INTEGER PAISA)
CREATE TABLE IF NOT EXISTS public.group_trip_wallets (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  trip_id UUID NOT NULL UNIQUE REFERENCES public.group_trips(id) ON DELETE CASCADE,
  target_amount_paisa BIGINT NOT NULL DEFAULT 0 CHECK (target_amount_paisa >= 0),
  balance_paisa BIGINT NOT NULL DEFAULT 0 CHECK (balance_paisa >= 0),
  currency TEXT NOT NULL DEFAULT 'BDT',
  status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'locked', 'settled', 'refunded')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_group_trip_wallets_trip ON public.group_trip_wallets(trip_id);

-- 3. GROUP WALLET TRANSACTIONS (DEPOSITS, BOOKING DEBITS, REFUNDS)
CREATE TABLE IF NOT EXISTS public.group_wallet_transactions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  wallet_id UUID NOT NULL REFERENCES public.group_trip_wallets(id) ON DELETE CASCADE,
  trip_id UUID NOT NULL REFERENCES public.group_trips(id) ON DELETE CASCADE,
  user_id UUID NOT NULL,
  user_name TEXT NOT NULL,
  transaction_type TEXT NOT NULL CHECK (transaction_type IN ('deposit', 'booking_payment', 'expense_payout', 'refund')),
  payment_method TEXT NOT NULL CHECK (payment_method IN ('bkash', 'nagad', 'rocket', 'bank', 'wallet', 'escrow')),
  amount_paisa BIGINT NOT NULL CHECK (amount_paisa > 0),
  trx_id TEXT NOT NULL,
  phone_number TEXT NULL,
  status TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('pending', 'completed', 'failed', 'refunded')),
  reference_id UUID NULL,
  description TEXT NOT NULL,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_wallet_tx_wallet ON public.group_wallet_transactions(wallet_id);
CREATE INDEX IF NOT EXISTS idx_wallet_tx_trip ON public.group_wallet_transactions(trip_id);
CREATE INDEX IF NOT EXISTS idx_wallet_tx_user ON public.group_wallet_transactions(user_id);
CREATE INDEX IF NOT EXISTS idx_wallet_tx_trx ON public.group_wallet_transactions(trx_id);

-- 4. GROUP TRIP BOOKINGS (HOTELS & VEHICLES PAID VIA SHARED WALLET)
CREATE TABLE IF NOT EXISTS public.group_trip_bookings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  trip_id UUID NOT NULL REFERENCES public.group_trips(id) ON DELETE CASCADE,
  wallet_id UUID NOT NULL REFERENCES public.group_trip_wallets(id) ON DELETE CASCADE,
  booking_type TEXT NOT NULL CHECK (booking_type IN ('hotel', 'vehicle', 'activity')),
  destination TEXT NOT NULL,
  title TEXT NOT NULL,
  provider_name TEXT NOT NULL,
  cost_paisa BIGINT NOT NULL CHECK (cost_paisa > 0),
  booking_reference TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'confirmed' CHECK (status IN ('pending', 'confirmed', 'cancelled', 'refunded')),
  paid_from_wallet BOOLEAN NOT NULL DEFAULT TRUE,
  booked_by UUID NOT NULL,
  booked_by_name TEXT NOT NULL,
  details JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_group_trip_bookings_trip ON public.group_trip_bookings(trip_id);
CREATE INDEX IF NOT EXISTS idx_group_trip_bookings_ref ON public.group_trip_bookings(booking_reference);

-- ============================================================================
-- ATOMIC STORED PROCEDURES
-- ============================================================================

-- Function 1: Atomic MFS Deposit to Group Escrow Wallet
CREATE OR REPLACE FUNCTION public.deposit_to_group_wallet(
  p_trip_id UUID,
  p_amount_paisa BIGINT,
  p_payment_method TEXT,
  p_trx_id TEXT,
  p_user_name TEXT,
  p_phone_number TEXT DEFAULT NULL,
  p_metadata JSONB DEFAULT '{}'::jsonb
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_caller UUID := auth.uid();
  v_wallet public.group_trip_wallets;
  v_tx_id UUID;
  v_new_balance BIGINT;
BEGIN
  IF p_amount_paisa <= 0 THEN
    RAISE EXCEPTION 'Deposit amount must be greater than zero';
  END IF;

  -- Ensure wallet exists, create if not
  INSERT INTO public.group_trip_wallets (trip_id, balance_paisa, target_amount_paisa)
  VALUES (p_trip_id, 0, 0)
  ON CONFLICT (trip_id) DO NOTHING;

  -- Lock wallet row FOR UPDATE
  SELECT * INTO v_wallet
  FROM public.group_trip_wallets
  WHERE trip_id = p_trip_id
  FOR UPDATE;

  IF v_wallet IS NULL THEN
    RAISE EXCEPTION 'Group trip wallet not found';
  END IF;

  IF v_wallet.status != 'active' THEN
    RAISE EXCEPTION 'Group wallet is not active for deposits (status: %)', v_wallet.status;
  END IF;

  -- Update wallet balance
  UPDATE public.group_trip_wallets
  SET
    balance_paisa = balance_paisa + p_amount_paisa,
    updated_at = NOW()
  WHERE id = v_wallet.id
  RETURNING balance_paisa INTO v_new_balance;

  -- Insert wallet transaction record
  INSERT INTO public.group_wallet_transactions (
    wallet_id,
    trip_id,
    user_id,
    user_name,
    transaction_type,
    payment_method,
    amount_paisa,
    trx_id,
    phone_number,
    status,
    description,
    metadata
  ) VALUES (
    v_wallet.id,
    p_trip_id,
    COALESCE(v_caller, '00000000-0000-0000-0000-000000000000'::uuid),
    p_user_name,
    'deposit',
    p_payment_method,
    p_amount_paisa,
    p_trx_id,
    p_phone_number,
    'completed',
    format('Deposit of ৳%s via %s by %s', (p_amount_paisa / 100)::text, UPPER(p_payment_method), p_user_name),
    p_metadata
  )
  RETURNING id INTO v_tx_id;

  RETURN jsonb_build_object(
    'wallet_id', v_wallet.id,
    'transaction_id', v_tx_id,
    'new_balance_paisa', v_new_balance,
    'trx_id', p_trx_id,
    'status', 'completed'
  );
END;
$$;

-- Function 2: Atomic Hotel & Car Booking from Shared Escrow Wallet
CREATE OR REPLACE FUNCTION public.book_from_group_wallet(
  p_trip_id UUID,
  p_booking_type TEXT,
  p_destination TEXT,
  p_title TEXT,
  p_provider_name TEXT,
  p_cost_paisa BIGINT,
  p_booked_by_name TEXT,
  p_details JSONB DEFAULT '{}'::jsonb
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_caller UUID := auth.uid();
  v_wallet public.group_trip_wallets;
  v_new_balance BIGINT;
  v_booking_ref TEXT;
  v_booking_id UUID;
  v_tx_id UUID;
BEGIN
  IF p_cost_paisa <= 0 THEN
    RAISE EXCEPTION 'Booking cost must be greater than zero';
  END IF;

  -- Lock wallet row
  SELECT * INTO v_wallet
  FROM public.group_trip_wallets
  WHERE trip_id = p_trip_id
  FOR UPDATE;

  IF v_wallet IS NULL THEN
    RAISE EXCEPTION 'Group trip wallet does not exist for this trip';
  END IF;

  IF v_wallet.balance_paisa < p_cost_paisa THEN
    RAISE EXCEPTION 'Insufficient escrow wallet balance. Available: ৳%, Required: ৳%',
      (v_wallet.balance_paisa / 100)::text, (p_cost_paisa / 100)::text;
  END IF;

  -- Deduct from wallet balance
  UPDATE public.group_trip_wallets
  SET
    balance_paisa = balance_paisa - p_cost_paisa,
    updated_at = NOW()
  WHERE id = v_wallet.id
  RETURNING balance_paisa INTO v_new_balance;

  -- Generate human-friendly booking reference
  v_booking_ref := format('SJ-%s-%s', UPPER(SUBSTRING(p_booking_type, 1, 3)), UPPER(SUBSTRING(gen_random_uuid()::text, 1, 8)));

  -- Record booking
  INSERT INTO public.group_trip_bookings (
    trip_id,
    wallet_id,
    booking_type,
    destination,
    title,
    provider_name,
    cost_paisa,
    booking_reference,
    status,
    paid_from_wallet,
    booked_by,
    booked_by_name,
    details
  ) VALUES (
    p_trip_id,
    v_wallet.id,
    p_booking_type,
    p_destination,
    p_title,
    p_provider_name,
    p_cost_paisa,
    v_booking_ref,
    'confirmed',
    TRUE,
    COALESCE(v_caller, '00000000-0000-0000-0000-000000000000'::uuid),
    p_booked_by_name,
    p_details
  )
  RETURNING id INTO v_booking_id;

  -- Record wallet transaction debit
  INSERT INTO public.group_wallet_transactions (
    wallet_id,
    trip_id,
    user_id,
    user_name,
    transaction_type,
    payment_method,
    amount_paisa,
    trx_id,
    status,
    reference_id,
    description,
    metadata
  ) VALUES (
    v_wallet.id,
    p_trip_id,
    COALESCE(v_caller, '00000000-0000-0000-0000-000000000000'::uuid),
    p_booked_by_name,
    'booking_payment',
    'escrow',
    p_cost_paisa,
    v_booking_ref,
    'completed',
    v_booking_id,
    format('Booking for %s (%s) paid from shared wallet', p_title, p_provider_name),
    p_details
  )
  RETURNING id INTO v_tx_id;

  -- Automatically add item to itinerary (trip_items)
  INSERT INTO public.trip_items (
    trip_id,
    day,
    title,
    cost_paisa,
    version,
    updated_by,
    order_index
  ) VALUES (
    p_trip_id,
    COALESCE((p_details->>'check_in_date')::date, CURRENT_DATE),
    format('[Booked] %s (%s)', p_title, p_provider_name),
    p_cost_paisa,
    1,
    v_caller,
    0
  );

  RETURN jsonb_build_object(
    'booking_id', v_booking_id,
    'booking_reference', v_booking_ref,
    'booking_type', p_booking_type,
    'title', p_title,
    'cost_paisa', p_cost_paisa,
    'new_wallet_balance_paisa', v_new_balance,
    'status', 'confirmed'
  );
END;
$$;

-- Function 3: Atomic Refund of Remaining Escrow Balance
CREATE OR REPLACE FUNCTION public.refund_group_wallet_remaining(
  p_trip_id UUID
)
RETURNS JSONB
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = public, pg_temp
AS $$
DECLARE
  v_wallet public.group_trip_wallets;
  v_remaining BIGINT;
  v_depositors_count INT;
  v_refund_per_user BIGINT;
  v_caller UUID := auth.uid();
BEGIN
  SELECT * INTO v_wallet
  FROM public.group_trip_wallets
  WHERE trip_id = p_trip_id
  FOR UPDATE;

  IF v_wallet IS NULL THEN
    RAISE EXCEPTION 'Wallet not found';
  END IF;

  v_remaining := v_wallet.balance_paisa;
  IF v_remaining <= 0 THEN
    RETURN jsonb_build_object(
      'refunded_paisa', 0,
      'status', 'zero_balance'
    );
  END IF;

  -- Count distinct members who deposited
  SELECT COUNT(DISTINCT user_id) INTO v_depositors_count
  FROM public.group_wallet_transactions
  WHERE wallet_id = v_wallet.id AND transaction_type = 'deposit';

  IF v_depositors_count = 0 THEN
    -- Fallback to trip members count
    SELECT COUNT(*) INTO v_depositors_count
    FROM public.group_members
    WHERE trip_id = p_trip_id;
  END IF;

  IF v_depositors_count = 0 THEN
    v_depositors_count := 1;
  END IF;

  v_refund_per_user := v_remaining / v_depositors_count;

  -- Update wallet balance to 0 and mark settled
  UPDATE public.group_trip_wallets
  SET
    balance_paisa = 0,
    status = 'settled',
    updated_at = NOW()
  WHERE id = v_wallet.id;

  -- Record refund transaction
  INSERT INTO public.group_wallet_transactions (
    wallet_id,
    trip_id,
    user_id,
    user_name,
    transaction_type,
    payment_method,
    amount_paisa,
    trx_id,
    status,
    description,
    metadata
  ) VALUES (
    v_wallet.id,
    p_trip_id,
    COALESCE(v_caller, '00000000-0000-0000-0000-000000000000'::uuid),
    'Trip Settlement',
    'refund',
    'wallet',
    v_remaining,
    format('REFUND-%s', UPPER(SUBSTRING(gen_random_uuid()::text, 1, 8))),
    'completed',
    format('Tour completed. Remaining escrow fund ৳%s refunded among %s friends', (v_remaining / 100)::text, v_depositors_count),
    jsonb_build_object(
      'refund_per_member_paisa', v_refund_per_user,
      'members_count', v_depositors_count
    )
  );

  RETURN jsonb_build_object(
    'refunded_total_paisa', v_remaining,
    'refund_per_member_paisa', v_refund_per_user,
    'depositors_count', v_depositors_count,
    'status', 'settled'
  );
END;
$$;

-- Permissions
GRANT EXECUTE ON FUNCTION public.deposit_to_group_wallet TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.book_from_group_wallet TO authenticated, service_role;
GRANT EXECUTE ON FUNCTION public.refund_group_wallet_remaining TO authenticated, service_role;

-- ============================================================================
-- ROW LEVEL SECURITY (RLS)
-- ============================================================================
ALTER TABLE public.group_trip_wallets ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.group_wallet_transactions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.group_trip_bookings ENABLE ROW LEVEL SECURITY;

-- Group Trip Wallets Policies
DROP POLICY IF EXISTS "Members can view trip wallet" ON public.group_trip_wallets;
CREATE POLICY "Members can view trip wallet"
  ON public.group_trip_wallets
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.group_members
      WHERE group_members.trip_id = group_trip_wallets.trip_id
        AND group_members.user_id = auth.uid()
    )
    OR EXISTS (
      SELECT 1 FROM public.group_trips
      WHERE group_trips.id = group_trip_wallets.trip_id
        AND group_trips.owner_id = auth.uid()
    )
  );

-- Group Wallet Transactions Policies
DROP POLICY IF EXISTS "Members can view wallet transactions" ON public.group_wallet_transactions;
CREATE POLICY "Members can view wallet transactions"
  ON public.group_wallet_transactions
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.group_members
      WHERE group_members.trip_id = group_wallet_transactions.trip_id
        AND group_members.user_id = auth.uid()
    )
    OR EXISTS (
      SELECT 1 FROM public.group_trips
      WHERE group_trips.id = group_wallet_transactions.trip_id
        AND group_trips.owner_id = auth.uid()
    )
  );

-- Group Trip Bookings Policies
DROP POLICY IF EXISTS "Members can view trip bookings" ON public.group_trip_bookings;
CREATE POLICY "Members can view trip bookings"
  ON public.group_trip_bookings
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.group_members
      WHERE group_members.trip_id = group_trip_bookings.trip_id
        AND group_members.user_id = auth.uid()
    )
    OR EXISTS (
      SELECT 1 FROM public.group_trips
      WHERE group_trips.id = group_trip_bookings.trip_id
        AND group_trips.owner_id = auth.uid()
    )
  );

-- Realtime Publication
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_publication WHERE pubname = 'supabase_realtime') THEN
    BEGIN
      ALTER PUBLICATION supabase_realtime ADD TABLE public.group_trip_wallets;
    EXCEPTION WHEN duplicate_object THEN NULL;
    END;
    BEGIN
      ALTER PUBLICATION supabase_realtime ADD TABLE public.group_wallet_transactions;
    EXCEPTION WHEN duplicate_object THEN NULL;
    END;
    BEGIN
      ALTER PUBLICATION supabase_realtime ADD TABLE public.group_trip_bookings;
    EXCEPTION WHEN duplicate_object THEN NULL;
    END;
  END IF;
END $$;
