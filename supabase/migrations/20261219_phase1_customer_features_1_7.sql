-- ============================================================================
-- Migration: 20261219_phase1_customer_features_1_7.sql
-- Phase 1a customer features 1-7 (ShopnoJatra):
--   1. Price watch: deterministic fare evaluation trail (forecasts are
--      moving-average / seasonal-baseline estimates only, never a promise).
--   2. Multi-city itineraries with versioned snapshots.
--   3. Live trip tracking: subscriptions + deduplicated provider events.
--      No live flight provider is configured; the API reports BLOCKED and
--      never fabricates gate / status data.
--   4. Offline sync manifests + change queue (already-booked artefacts only;
--      live booking offline is never claimed).
--   5. Document wallet: metadata + shares + audit (audit never stores
--      document numbers or file content).
--   6. Currency & expenses: frozen FX snapshots, integer minor units,
--      Decimal math; old expenses are never revalued at today's rate.
--   7. Packing lists: forecast vs climate basis kept separate.
-- Money rule: BDT amounts are integer paisa (1 BDT = 100 paisa).
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. PRICE WATCH EVALUATIONS -------------------------------------------------
CREATE TABLE IF NOT EXISTS public.price_alert_evaluations (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  alert_id UUID NOT NULL REFERENCES public.price_alerts(id) ON DELETE CASCADE,
  user_id UUID NOT NULL,
  evaluated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  snapshot_price_paisa BIGINT NOT NULL CHECK (snapshot_price_paisa > 0),
  median_price_paisa BIGINT CHECK (median_price_paisa IS NULL OR median_price_paisa > 0),
  rule_triggered TEXT NOT NULL DEFAULT 'none'
    CHECK (rule_triggered IN ('target', 'drop_percent', 'median', 'none')),
  triggered BOOLEAN NOT NULL DEFAULT FALSE,
  suppressed BOOLEAN NOT NULL DEFAULT FALSE,
  suppress_reason TEXT NOT NULL DEFAULT 'none'
    CHECK (suppress_reason IN ('none', 'cooldown', 'duplicate', 'quiet_hours')),
  notified_at TIMESTAMPTZ,
  detail JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_price_alert_eval_alert ON public.price_alert_evaluations(alert_id);
CREATE INDEX IF NOT EXISTS idx_price_alert_eval_user ON public.price_alert_evaluations(user_id);
CREATE INDEX IF NOT EXISTS idx_price_alert_eval_time ON public.price_alert_evaluations(evaluated_at);

-- 2. MULTI-CITY TRIPS --------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.multi_city_trips (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL,
  title TEXT NOT NULL,
  currency TEXT NOT NULL DEFAULT 'BDT',
  status TEXT NOT NULL DEFAULT 'draft'
    CHECK (status IN ('draft', 'confirmed', 'cancelled')),
  total_price_paisa BIGINT NOT NULL DEFAULT 0 CHECK (total_price_paisa >= 0),
  version_no INTEGER NOT NULL DEFAULT 1,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_multi_city_trips_user ON public.multi_city_trips(user_id);

CREATE TABLE IF NOT EXISTS public.multi_city_legs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  trip_id UUID NOT NULL REFERENCES public.multi_city_trips(id) ON DELETE CASCADE,
  seq INTEGER NOT NULL CHECK (seq >= 1),
  origin TEXT NOT NULL,
  destination TEXT NOT NULL,
  depart_date DATE NOT NULL,
  transport_type TEXT NOT NULL DEFAULT 'flight'
    CHECK (transport_type IN ('flight', 'train', 'bus', 'launch', 'car')),
  transport_price_paisa BIGINT NOT NULL DEFAULT 0 CHECK (transport_price_paisa >= 0),
  transport_provider TEXT,
  hotel_name TEXT,
  hotel_price_paisa_per_night BIGINT NOT NULL DEFAULT 0 CHECK (hotel_price_paisa_per_night >= 0),
  nights INTEGER NOT NULL DEFAULT 0 CHECK (nights >= 0),
  notes TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (trip_id, seq),
  CHECK (origin <> destination)
);
CREATE INDEX IF NOT EXISTS idx_multi_city_legs_trip ON public.multi_city_legs(trip_id);

CREATE TABLE IF NOT EXISTS public.multi_city_trip_versions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  trip_id UUID NOT NULL REFERENCES public.multi_city_trips(id) ON DELETE CASCADE,
  version_no INTEGER NOT NULL,
  snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (trip_id, version_no)
);

-- 3. LIVE TRIP TRACKING -------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.live_trip_subscriptions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL,
  trip_ref TEXT,
  flight_number TEXT NOT NULL,
  depart_date DATE NOT NULL,
  provider TEXT NOT NULL DEFAULT 'mock'
    CHECK (provider IN ('mock', 'flightaware')),
  status TEXT NOT NULL DEFAULT 'active'
    CHECK (status IN ('active', 'completed', 'cancelled')),
  last_polled_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_live_trip_sub_user ON public.live_trip_subscriptions(user_id);

CREATE TABLE IF NOT EXISTS public.live_trip_events (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  subscription_id UUID NOT NULL REFERENCES public.live_trip_subscriptions(id) ON DELETE CASCADE,
  event_key TEXT NOT NULL,
  event_type TEXT NOT NULL
    CHECK (event_type IN ('gate_change', 'delay', 'cancellation', 'status', 'departed', 'arrived')),
  occurred_at TIMESTAMPTZ NOT NULL,
  payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  is_mock BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (subscription_id, event_key)
);
CREATE INDEX IF NOT EXISTS idx_live_trip_events_sub ON public.live_trip_events(subscription_id);

-- 4. OFFLINE SYNC ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.offline_sync_manifests (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL,
  device_id TEXT NOT NULL,
  version INTEGER NOT NULL DEFAULT 1 CHECK (version >= 1),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  UNIQUE (user_id, device_id)
);

CREATE TABLE IF NOT EXISTS public.offline_sync_changes (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  manifest_id UUID NOT NULL REFERENCES public.offline_sync_manifests(id) ON DELETE CASCADE,
  entity_type TEXT NOT NULL
    CHECK (entity_type IN ('ticket', 'itinerary', 'hotel', 'emergency_contact')),
  entity_id TEXT NOT NULL,
  operation TEXT NOT NULL DEFAULT 'upsert'
    CHECK (operation IN ('upsert', 'delete')),
  payload JSONB NOT NULL DEFAULT '{}'::jsonb,
  client_version INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'applied', 'conflicted')),
  server_version INTEGER,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_offline_sync_changes_manifest ON public.offline_sync_changes(manifest_id);

-- 5. DOCUMENT WALLET ---------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.document_wallet_items (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL,
  doc_type TEXT NOT NULL
    CHECK (doc_type IN ('passport', 'visa', 'ticket', 'nid', 'other')),
  title TEXT NOT NULL,
  file_key TEXT,
  mime_type TEXT,
  size_bytes BIGINT CHECK (size_bytes IS NULL OR size_bytes >= 0),
  expires_on DATE,
  metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_doc_wallet_user ON public.document_wallet_items(user_id);

CREATE TABLE IF NOT EXISTS public.document_wallet_shares (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  item_id UUID NOT NULL REFERENCES public.document_wallet_items(id) ON DELETE CASCADE,
  shared_by UUID NOT NULL,
  shared_with TEXT NOT NULL,
  token_hash TEXT NOT NULL,
  expires_at TIMESTAMPTZ NOT NULL,
  revoked BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_doc_wallet_shares_item ON public.document_wallet_shares(item_id);

CREATE TABLE IF NOT EXISTS public.document_wallet_audit (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  item_id UUID NOT NULL REFERENCES public.document_wallet_items(id) ON DELETE CASCADE,
  user_id UUID NOT NULL,
  action TEXT NOT NULL
    CHECK (action IN ('created', 'viewed', 'downloaded', 'shared', 'share_revoked', 'deleted')),
  detail JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_doc_wallet_audit_item ON public.document_wallet_audit(item_id);

-- 6. CURRENCY & EXPENSES ------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.exchange_rate_snapshots (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  currency TEXT NOT NULL,
  rate_bdt_per_unit NUMERIC(18, 8) NOT NULL CHECK (rate_bdt_per_unit > 0),
  source TEXT NOT NULL DEFAULT 'manual',
  captured_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_fx_currency_time ON public.exchange_rate_snapshots(currency, captured_at DESC);

CREATE TABLE IF NOT EXISTS public.customer_trip_expenses (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  trip_ref TEXT NOT NULL,
  user_id UUID NOT NULL,
  category TEXT NOT NULL DEFAULT 'other'
    CHECK (category IN ('transport', 'stay', 'food', 'activity', 'other')),
  amount_minor BIGINT NOT NULL CHECK (amount_minor > 0),
  currency TEXT NOT NULL DEFAULT 'BDT',
  rate_snapshot_id UUID REFERENCES public.exchange_rate_snapshots(id) ON DELETE SET NULL,
  amount_bdt_paisa BIGINT NOT NULL CHECK (amount_bdt_paisa >= 0),
  paid_by TEXT NOT NULL DEFAULT 'me',
  note TEXT,
  spent_on DATE NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_customer_trip_expenses_trip ON public.customer_trip_expenses(trip_ref);
CREATE INDEX IF NOT EXISTS idx_customer_trip_expenses_user ON public.customer_trip_expenses(user_id);

CREATE TABLE IF NOT EXISTS public.customer_expense_splits (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  expense_id UUID NOT NULL REFERENCES public.customer_trip_expenses(id) ON DELETE CASCADE,
  member TEXT NOT NULL,
  share_minor BIGINT NOT NULL CHECK (share_minor >= 0),
  share_bdt_paisa BIGINT NOT NULL CHECK (share_bdt_paisa >= 0),
  UNIQUE (expense_id, member)
);

CREATE TABLE IF NOT EXISTS public.customer_expense_settlements (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  trip_ref TEXT NOT NULL,
  from_member TEXT NOT NULL,
  to_member TEXT NOT NULL,
  amount_bdt_paisa BIGINT NOT NULL CHECK (amount_bdt_paisa > 0),
  status TEXT NOT NULL DEFAULT 'pending'
    CHECK (status IN ('pending', 'settled')),
  computed_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CHECK (from_member <> to_member)
);
CREATE INDEX IF NOT EXISTS idx_customer_expense_settlements_trip ON public.customer_expense_settlements(trip_ref);

-- 7. PACKING LISTS ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.packing_lists (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL,
  trip_ref TEXT,
  destination TEXT NOT NULL,
  start_date DATE NOT NULL,
  end_date DATE NOT NULL,
  source_kind TEXT NOT NULL DEFAULT 'climate'
    CHECK (source_kind IN ('forecast', 'climate')),
  forecast_status TEXT NOT NULL DEFAULT 'climate_only'
    CHECK (forecast_status IN ('ok', 'blocked_no_provider', 'climate_only')),
  weather_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CHECK (end_date >= start_date)
);
CREATE INDEX IF NOT EXISTS idx_packing_lists_user ON public.packing_lists(user_id);

CREATE TABLE IF NOT EXISTS public.packing_items (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  list_id UUID NOT NULL REFERENCES public.packing_lists(id) ON DELETE CASCADE,
  name TEXT NOT NULL,
  category TEXT NOT NULL DEFAULT 'gear'
    CHECK (category IN ('clothing', 'rain', 'health', 'documents', 'gear')),
  required BOOLEAN NOT NULL DEFAULT TRUE,
  checked BOOLEAN NOT NULL DEFAULT FALSE,
  reason TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_packing_items_list ON public.packing_items(list_id);

-- RLS: owner-only access on user-owned tables --------------------------------
ALTER TABLE public.price_alert_evaluations ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.multi_city_trips ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.multi_city_legs ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.multi_city_trip_versions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.live_trip_subscriptions ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.live_trip_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.offline_sync_manifests ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.offline_sync_changes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_wallet_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_wallet_shares ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.document_wallet_audit ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.exchange_rate_snapshots ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.customer_trip_expenses ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.customer_expense_splits ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.customer_expense_settlements ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.packing_lists ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.packing_items ENABLE ROW LEVEL SECURITY;

-- Owner tables carry user_id directly; child tables inherit access through
-- their parent row (legs/versions via trip, events via subscription, changes
-- via manifest, splits via expense, items via packing list, shares via item).
DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY[
    'price_alert_evaluations', 'multi_city_trips', 'live_trip_subscriptions',
    'offline_sync_manifests', 'document_wallet_items',
    'document_wallet_audit', 'customer_trip_expenses', 'packing_lists'
  ] LOOP
    EXECUTE format('DROP POLICY IF EXISTS %I ON public.%I', t || '_owner', t);
    EXECUTE format(
      'CREATE POLICY %I ON public.%I '
      'USING (auth.uid() = user_id) WITH CHECK (auth.uid() = user_id)',
      t || '_owner', t);
  END LOOP;
END $$;

DROP POLICY IF EXISTS multi_city_legs_owner_all ON public.multi_city_legs;
CREATE POLICY multi_city_legs_owner_all ON public.multi_city_legs
  USING (EXISTS (SELECT 1 FROM public.multi_city_trips t WHERE t.id = multi_city_legs.trip_id AND t.user_id = auth.uid()))
  WITH CHECK (EXISTS (SELECT 1 FROM public.multi_city_trips t WHERE t.id = multi_city_legs.trip_id AND t.user_id = auth.uid()));
DROP POLICY IF EXISTS multi_city_trip_versions_owner_all ON public.multi_city_trip_versions;
CREATE POLICY multi_city_trip_versions_owner_all ON public.multi_city_trip_versions
  USING (EXISTS (SELECT 1 FROM public.multi_city_trips t WHERE t.id = multi_city_trip_versions.trip_id AND t.user_id = auth.uid()))
  WITH CHECK (EXISTS (SELECT 1 FROM public.multi_city_trips t WHERE t.id = multi_city_trip_versions.trip_id AND t.user_id = auth.uid()));
DROP POLICY IF EXISTS live_trip_events_owner_all ON public.live_trip_events;
CREATE POLICY live_trip_events_owner_all ON public.live_trip_events
  USING (EXISTS (SELECT 1 FROM public.live_trip_subscriptions s WHERE s.id = live_trip_events.subscription_id AND s.user_id = auth.uid()))
  WITH CHECK (EXISTS (SELECT 1 FROM public.live_trip_subscriptions s WHERE s.id = live_trip_events.subscription_id AND s.user_id = auth.uid()));
DROP POLICY IF EXISTS offline_sync_changes_owner_all ON public.offline_sync_changes;
CREATE POLICY offline_sync_changes_owner_all ON public.offline_sync_changes
  USING (EXISTS (SELECT 1 FROM public.offline_sync_manifests m WHERE m.id = offline_sync_changes.manifest_id AND m.user_id = auth.uid()))
  WITH CHECK (EXISTS (SELECT 1 FROM public.offline_sync_manifests m WHERE m.id = offline_sync_changes.manifest_id AND m.user_id = auth.uid()));
DROP POLICY IF EXISTS document_wallet_shares_owner_all ON public.document_wallet_shares;
CREATE POLICY document_wallet_shares_owner_all ON public.document_wallet_shares
  USING (auth.uid() = shared_by)
  WITH CHECK (auth.uid() = shared_by);
DROP POLICY IF EXISTS customer_expense_splits_owner_all ON public.customer_expense_splits;
CREATE POLICY customer_expense_splits_owner_all ON public.customer_expense_splits
  USING (EXISTS (SELECT 1 FROM public.customer_trip_expenses e WHERE e.id = customer_expense_splits.expense_id AND e.user_id = auth.uid()))
  WITH CHECK (EXISTS (SELECT 1 FROM public.customer_trip_expenses e WHERE e.id = customer_expense_splits.expense_id AND e.user_id = auth.uid()));
DROP POLICY IF EXISTS customer_expense_settlements_owner_all ON public.customer_expense_settlements;
CREATE POLICY customer_expense_settlements_owner_all ON public.customer_expense_settlements
  USING (EXISTS (SELECT 1 FROM public.customer_trip_expenses e WHERE e.trip_ref = customer_expense_settlements.trip_ref AND e.user_id = auth.uid()))
  WITH CHECK (EXISTS (SELECT 1 FROM public.customer_trip_expenses e WHERE e.trip_ref = customer_expense_settlements.trip_ref AND e.user_id = auth.uid()));
DROP POLICY IF EXISTS packing_items_owner_all ON public.packing_items;
CREATE POLICY packing_items_owner_all ON public.packing_items
  USING (EXISTS (SELECT 1 FROM public.packing_lists l WHERE l.id = packing_items.list_id AND l.user_id = auth.uid()))
  WITH CHECK (EXISTS (SELECT 1 FROM public.packing_lists l WHERE l.id = packing_items.list_id AND l.user_id = auth.uid()));

-- exchange_rate_snapshots has no user_id: readable by any authenticated user,
-- writable by service role only (no owner policy; keep RLS with a read policy).
DROP POLICY IF EXISTS exchange_rate_snapshots_read_all ON public.exchange_rate_snapshots;
CREATE POLICY exchange_rate_snapshots_read_all
  ON public.exchange_rate_snapshots FOR SELECT USING (auth.role() = 'authenticated');
