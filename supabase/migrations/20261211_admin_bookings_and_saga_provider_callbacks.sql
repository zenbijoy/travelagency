-- Migration: Admin Bookings Operations, 16-Status Lifecycle, All 9 Verticals & Saga Provider Callbacks

BEGIN;

-- 1. Operational assignment & metadata columns on public.bookings
ALTER TABLE public.bookings
  ADD COLUMN IF NOT EXISTS assigned_agent_id UUID,
  ADD COLUMN IF NOT EXISTS assigned_guide_id UUID,
  ADD COLUMN IF NOT EXISTS assigned_vehicle_id UUID,
  ADD COLUMN IF NOT EXISTS booking_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
  ADD COLUMN IF NOT EXISTS rejected_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS held_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS rescheduled_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_bookings_assigned_agent ON public.bookings (assigned_agent_id);
CREATE INDEX IF NOT EXISTS idx_bookings_assigned_guide ON public.bookings (assigned_guide_id);
CREATE INDEX IF NOT EXISTS idx_bookings_assigned_vehicle ON public.bookings (assigned_vehicle_id);

-- 2. Widen legacy CHECK constraints if present on unpartitioned bookings/booking_items tables
DO $$
BEGIN
  IF EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'bookings_product_type_check' AND conrelid = 'public.bookings'::regclass
  ) THEN
    ALTER TABLE public.bookings DROP CONSTRAINT bookings_product_type_check;
  END IF;

  IF EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'bookings_status_check' AND conrelid = 'public.bookings'::regclass
  ) THEN
    ALTER TABLE public.bookings DROP CONSTRAINT bookings_status_check;
  END IF;

  IF EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname = 'booking_items_product_type_check' AND conrelid = 'public.booking_items'::regclass
  ) THEN
    ALTER TABLE public.booking_items DROP CONSTRAINT booking_items_product_type_check;
  END IF;
EXCEPTION WHEN undefined_table THEN
  NULL;
END $$;

ALTER TABLE public.bookings
  ADD CONSTRAINT bookings_product_type_check CHECK (
    product_type IN (
      'flight', 'hotel', 'tour', 'package', 'bus', 'train', 'launch',
      'guide', 'vehicle', 'car', 'insurance', 'visa', 'transport'
    )
  );

ALTER TABLE public.bookings
  ADD CONSTRAINT bookings_status_check CHECK (
    status IN (
      'draft', 'pending', 'details_pending', 'awaiting_payment', 'payment_pending',
      'payment_processing', 'paid', 'processing', 'reserving', 'confirmed',
      'partially_confirmed', 'ticketed', 'completed', 'cancellation_requested',
      'cancelled', 'refund_requested', 'partially_refunded', 'refunded',
      'failed', 'on_hold'
    )
  );

ALTER TABLE public.booking_items
  ADD CONSTRAINT booking_items_product_type_check CHECK (
    product_type IN (
      'flight', 'hotel', 'tour', 'package', 'bus', 'train', 'launch',
      'guide', 'vehicle', 'car', 'insurance', 'visa', 'transport'
    )
  );

-- 3. Extend booking_documents for admin uploads & PDF archive references
CREATE TABLE IF NOT EXISTS public.booking_documents (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  booking_id UUID NOT NULL,
  document_type VARCHAR(100) NOT NULL DEFAULT 'document',
  document_url TEXT,
  document_path VARCHAR(500),
  generated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE public.booking_documents
  ADD COLUMN IF NOT EXISTS title TEXT,
  ADD COLUMN IF NOT EXISTS mime_type TEXT,
  ADD COLUMN IF NOT EXISTS size_bytes INTEGER,
  ADD COLUMN IF NOT EXISTS uploaded_by UUID,
  ADD COLUMN IF NOT EXISTS notes TEXT;

CREATE INDEX IF NOT EXISTS idx_booking_documents_booking_id ON public.booking_documents (booking_id);

ALTER TABLE public.booking_documents ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS booking_documents_admin_all ON public.booking_documents;
CREATE POLICY booking_documents_admin_all ON public.booking_documents
  FOR ALL TO authenticated
  USING (public.is_admin() OR EXISTS (SELECT 1 FROM public.bookings b WHERE b.id = booking_id AND b.user_id = (SELECT auth.uid())))
  WITH CHECK (public.is_admin());

COMMIT;
