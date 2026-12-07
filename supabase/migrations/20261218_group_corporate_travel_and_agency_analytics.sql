-- ============================================================================
-- Migration: 20261218_group_corporate_travel_and_agency_analytics.sql
-- Module: Corporate & Group Travel Management (office / school / family
--         groups with approval workflow, per-member bookings, one invoice
--         with split payments) + Agency Analytics (computed live from
--         bookings / agency_commissions, so no new analytics tables).
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- 1. CORPORATE GROUPS -------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.corporate_groups (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  agency_id UUID REFERENCES public.agencies(id) ON DELETE SET NULL,
  tenant_id UUID REFERENCES public.tenants(id) ON DELETE SET NULL,
  created_by UUID NOT NULL,
  name TEXT NOT NULL,
  group_type TEXT NOT NULL DEFAULT 'office'
    CHECK (group_type IN ('office', 'school', 'family', 'other')),
  organisation_name TEXT,
  contact_name TEXT,
  contact_email TEXT,
  contact_phone TEXT,
  destination TEXT NOT NULL,
  start_date DATE NOT NULL,
  end_date DATE NOT NULL,
  expected_members INTEGER NOT NULL DEFAULT 1 CHECK (expected_members >= 1),
  currency TEXT NOT NULL DEFAULT 'BDT',
  notes TEXT,
  status TEXT NOT NULL DEFAULT 'requested'
    CHECK (status IN ('requested', 'manager_approved', 'agency_approved',
                      'confirmed', 'rejected', 'cancelled')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  CHECK (end_date >= start_date)
);

CREATE INDEX IF NOT EXISTS idx_corporate_groups_agency ON public.corporate_groups(agency_id);
CREATE INDEX IF NOT EXISTS idx_corporate_groups_tenant ON public.corporate_groups(tenant_id);
CREATE INDEX IF NOT EXISTS idx_corporate_groups_status ON public.corporate_groups(status);
CREATE INDEX IF NOT EXISTS idx_corporate_groups_created_by ON public.corporate_groups(created_by);
CREATE INDEX IF NOT EXISTS idx_corporate_groups_dates ON public.corporate_groups(start_date, end_date);

-- 2. CORPORATE GROUP MEMBERS ------------------------------------------------
CREATE TABLE IF NOT EXISTS public.corporate_group_members (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  group_id UUID NOT NULL REFERENCES public.corporate_groups(id) ON DELETE CASCADE,
  user_id UUID,
  full_name TEXT NOT NULL,
  age INTEGER CHECK (age IS NULL OR (age >= 0 AND age <= 120)),
  role TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('member', 'lead')),
  passport_number TEXT,
  nid_number TEXT,
  meal_preference TEXT,
  special_needs TEXT,
  phone TEXT,
  email TEXT,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_corp_group_members_group ON public.corporate_group_members(group_id);
CREATE INDEX IF NOT EXISTS idx_corp_group_members_user ON public.corporate_group_members(user_id);

-- 3. CORPORATE GROUP BOOKINGS ------------------------------------------------
CREATE TABLE IF NOT EXISTS public.corporate_group_bookings (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  group_id UUID NOT NULL REFERENCES public.corporate_groups(id) ON DELETE CASCADE,
  product_type TEXT NOT NULL
    CHECK (product_type IN ('flight', 'hotel', 'package', 'tour', 'train')),
  product_name TEXT NOT NULL,
  provider_name TEXT,
  per_member_price_paisa BIGINT NOT NULL CHECK (per_member_price_paisa > 0),
  member_count INTEGER NOT NULL CHECK (member_count >= 1),
  total_price_paisa BIGINT NOT NULL CHECK (total_price_paisa > 0),
  currency TEXT NOT NULL DEFAULT 'BDT',
  booking_reference TEXT NOT NULL UNIQUE,
  status TEXT NOT NULL DEFAULT 'confirmed' CHECK (status IN ('confirmed', 'cancelled')),
  details JSONB NOT NULL DEFAULT '{}'::jsonb,
  booked_by UUID NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_corp_group_bookings_group ON public.corporate_group_bookings(group_id);
CREATE INDEX IF NOT EXISTS idx_corp_group_bookings_ref ON public.corporate_group_bookings(booking_reference);
CREATE INDEX IF NOT EXISTS idx_corp_group_bookings_product ON public.corporate_group_bookings(product_type);

-- 4. CORPORATE GROUP APPROVAL HISTORY -----------------------------------------
CREATE TABLE IF NOT EXISTS public.corporate_group_approvals (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  group_id UUID NOT NULL REFERENCES public.corporate_groups(id) ON DELETE CASCADE,
  decided_by UUID NOT NULL,
  decided_by_name TEXT,
  decision TEXT NOT NULL
    CHECK (decision IN ('approve_manager', 'approve_agency', 'confirm', 'reject', 'cancel')),
  from_status TEXT NOT NULL,
  to_status TEXT NOT NULL,
  note TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_corp_group_approvals_group ON public.corporate_group_approvals(group_id);
CREATE INDEX IF NOT EXISTS idx_corp_group_approvals_decider ON public.corporate_group_approvals(decided_by);

-- 5. CORPORATE GROUP INVOICES --------------------------------------------------
CREATE TABLE IF NOT EXISTS public.corporate_group_invoices (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  group_id UUID NOT NULL REFERENCES public.corporate_groups(id) ON DELETE CASCADE,
  invoice_number TEXT NOT NULL UNIQUE,
  total_paisa BIGINT NOT NULL DEFAULT 0 CHECK (total_paisa >= 0),
  advance_paisa BIGINT NOT NULL DEFAULT 0 CHECK (advance_paisa >= 0),
  paid_paisa BIGINT NOT NULL DEFAULT 0 CHECK (paid_paisa >= 0),
  balance_paisa BIGINT NOT NULL DEFAULT 0 CHECK (balance_paisa >= 0),
  currency TEXT NOT NULL DEFAULT 'BDT',
  due_date DATE,
  status TEXT NOT NULL DEFAULT 'unpaid'
    CHECK (status IN ('unpaid', 'partially_paid', 'paid', 'cancelled')),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_corp_group_invoices_group ON public.corporate_group_invoices(group_id);
CREATE INDEX IF NOT EXISTS idx_corp_group_invoices_number ON public.corporate_group_invoices(invoice_number);

-- 6. CORPORATE GROUP PAYMENTS ----------------------------------------------------
CREATE TABLE IF NOT EXISTS public.corporate_group_payments (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  group_id UUID NOT NULL REFERENCES public.corporate_groups(id) ON DELETE CASCADE,
  invoice_id UUID NOT NULL REFERENCES public.corporate_group_invoices(id) ON DELETE CASCADE,
  paid_by_member_id UUID REFERENCES public.corporate_group_members(id) ON DELETE SET NULL,
  paid_by_user_id UUID NOT NULL,
  payment_method TEXT NOT NULL
    CHECK (payment_method IN ('bkash', 'nagad', 'rocket', 'bank', 'card', 'cash')),
  amount_paisa BIGINT NOT NULL CHECK (amount_paisa > 0),
  currency TEXT NOT NULL DEFAULT 'BDT',
  transaction_reference TEXT,
  status TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('completed', 'failed', 'refunded')),
  split_shares JSONB NOT NULL DEFAULT '{}'::jsonb,
  note TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_corp_group_payments_group ON public.corporate_group_payments(group_id);
CREATE INDEX IF NOT EXISTS idx_corp_group_payments_invoice ON public.corporate_group_payments(invoice_id);

-- ============================================================================
-- ROW LEVEL SECURITY (RLS)
-- The FastAPI backend enforces tenant / agency isolation in the service
-- layer; these policies are the defence-in-depth floor for direct
-- Supabase access: group creators and members can read their own group,
-- everyone else gets nothing (admins use the service_role key).
-- ============================================================================
ALTER TABLE public.corporate_groups ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.corporate_group_members ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.corporate_group_bookings ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.corporate_group_approvals ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.corporate_group_invoices ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.corporate_group_payments ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Creators and members can view corporate group" ON public.corporate_groups;
CREATE POLICY "Creators and members can view corporate group"
  ON public.corporate_groups
  FOR SELECT
  TO authenticated
  USING (
    created_by = auth.uid()
    OR EXISTS (
      SELECT 1 FROM public.corporate_group_members
      WHERE corporate_group_members.group_id = corporate_groups.id
        AND corporate_group_members.user_id = auth.uid()
        AND corporate_group_members.is_active
    )
  );

DROP POLICY IF EXISTS "Members can view group members" ON public.corporate_group_members;
CREATE POLICY "Members can view group members"
  ON public.corporate_group_members
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.corporate_groups
      WHERE corporate_groups.id = corporate_group_members.group_id
        AND corporate_groups.created_by = auth.uid()
    )
    OR corporate_group_members.user_id = auth.uid()
  );

DROP POLICY IF EXISTS "Members can view group bookings" ON public.corporate_group_bookings;
CREATE POLICY "Members can view group bookings"
  ON public.corporate_group_bookings
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.corporate_groups
      WHERE corporate_groups.id = corporate_group_bookings.group_id
        AND corporate_groups.created_by = auth.uid()
    )
    OR EXISTS (
      SELECT 1 FROM public.corporate_group_members
      WHERE corporate_group_members.group_id = corporate_group_bookings.group_id
        AND corporate_group_members.user_id = auth.uid()
        AND corporate_group_members.is_active
    )
  );

DROP POLICY IF EXISTS "Members can view group approvals" ON public.corporate_group_approvals;
CREATE POLICY "Members can view group approvals"
  ON public.corporate_group_approvals
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.corporate_groups
      WHERE corporate_groups.id = corporate_group_approvals.group_id
        AND corporate_groups.created_by = auth.uid()
    )
  );

DROP POLICY IF EXISTS "Members can view group invoices" ON public.corporate_group_invoices;
CREATE POLICY "Members can view group invoices"
  ON public.corporate_group_invoices
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.corporate_groups
      WHERE corporate_groups.id = corporate_group_invoices.group_id
        AND corporate_groups.created_by = auth.uid()
    )
  );

DROP POLICY IF EXISTS "Members can view group payments" ON public.corporate_group_payments;
CREATE POLICY "Members can view group payments"
  ON public.corporate_group_payments
  FOR SELECT
  TO authenticated
  USING (
    EXISTS (
      SELECT 1 FROM public.corporate_groups
      WHERE corporate_groups.id = corporate_group_payments.group_id
        AND corporate_groups.created_by = auth.uid()
    )
  );
