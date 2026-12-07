-- ============================================================================
-- ADMIN RBAC ROLES & PERMISSIONS - GRANULAR ROLE-BASED ACCESS CONTROL
-- Adds admin_role_permissions join table and extends admin_roles with slug/is_active
-- ============================================================================

-- Extend existing admin_roles table with slug and is_active columns
ALTER TABLE admin_roles
  ADD COLUMN IF NOT EXISTS slug VARCHAR(100) UNIQUE,
  ADD COLUMN IF NOT EXISTS is_active BOOLEAN DEFAULT TRUE;

-- Backfill slug from name for existing rows
UPDATE admin_roles SET slug = lower(regexp_replace(name, '\s+', '_', 'g')) WHERE slug IS NULL;

-- admin_role_permissions: join table granting individual permissions to roles
CREATE TABLE IF NOT EXISTS admin_role_permissions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  role_id UUID NOT NULL REFERENCES admin_roles(id) ON DELETE CASCADE,
  permission VARCHAR(100) NOT NULL,
  created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
  UNIQUE(role_id, permission)
);

CREATE INDEX IF NOT EXISTS idx_admin_role_permissions_role_id ON admin_role_permissions(role_id);
CREATE INDEX IF NOT EXISTS idx_admin_role_permissions_permission ON admin_role_permissions(permission);

ALTER TABLE admin_role_permissions ENABLE ROW LEVEL SECURITY;

CREATE POLICY admin_role_permissions_select ON admin_role_permissions FOR SELECT
  USING (
    EXISTS (
      SELECT 1 FROM admin_users
      WHERE admin_users.user_id = auth.uid()
        AND admin_users.role = 'super_admin'::admin_role
    )
  );

-- Seed system roles (idempotent)
INSERT INTO admin_roles (name, slug, description, is_system, is_active)
VALUES
  ('Super Admin', 'super_admin', 'Full root governance across all modules', TRUE, TRUE),
  ('Main Admin', 'main_admin', 'Near-full platform access, cannot modify RBAC itself', TRUE, TRUE),
  ('Ops Admin', 'ops_admin', 'Agency, KYC, and hotel operations', TRUE, TRUE),
  ('Booking Admin', 'booking_admin', 'Booking lifecycle management', TRUE, TRUE),
  ('Flight Admin', 'flight_admin', 'Flight operations and inventory', TRUE, TRUE),
  ('Hotel Admin', 'hotel_admin', 'Hotel property management', TRUE, TRUE),
  ('Tour Admin', 'tour_admin', 'Tour and package operations', TRUE, TRUE),
  ('Agency Admin', 'agency_admin', 'Agency onboarding and management', TRUE, TRUE),
  ('Finance Admin', 'finance_admin', 'Treasury, settlements, payouts', TRUE, TRUE),
  ('Accountant Admin', 'accountant_admin', 'Reports, payments view, commissions', TRUE, TRUE),
  ('Marketing Admin', 'marketing_admin', 'Marketing campaigns and ads', TRUE, TRUE),
  ('Content Admin', 'content_admin', 'Destinations, reviews, content moderation', TRUE, TRUE),
  ('Support Admin', 'support_admin', 'Customer support desk', TRUE, TRUE),
  ('Fraud Analyst', 'fraud_admin', 'Refunds, monitoring, fraud analysis', TRUE, TRUE),
  ('Read-Only', 'readonly', 'Compliance and audit, zero mutations', TRUE, TRUE),
  ('Custom Role', 'custom_role', 'User-defined role with individually assigned permissions', TRUE, TRUE)
ON CONFLICT (slug) DO NOTHING;

-- ============================================================================
-- END OF ADMIN RBAC MIGRATION
-- ============================================================================
