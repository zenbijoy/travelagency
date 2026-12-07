-- ============================================================================
-- COUPONS, MARKETING CAMPAIGNS & COUPON REDEMPTIONS
-- DB-backed replacement for ride_service.PROMO_CATALOG hardcoded dictionary.
-- Tables: promo_codes, marketing_campaigns, coupon_redemptions
-- ============================================================================

CREATE TABLE IF NOT EXISTS marketing_campaigns (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  name VARCHAR(200) NOT NULL,
  slug VARCHAR(100) NOT NULL UNIQUE,
  description TEXT,
  channel VARCHAR(40) NOT NULL DEFAULT 'app',
  target_audience JSONB NOT NULL DEFAULT '{}'::jsonb,
  budget_paisa BIGINT NOT NULL DEFAULT 0,
  spent_paisa BIGINT NOT NULL DEFAULT 0,
  starts_at TIMESTAMP WITH TIME ZONE NOT NULL,
  expires_at TIMESTAMP WITH TIME ZONE,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_by UUID,
  created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
  updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_marketing_campaigns_slug ON marketing_campaigns(slug);
CREATE INDEX IF NOT EXISTS ix_marketing_campaigns_is_active ON marketing_campaigns(is_active);

CREATE TABLE IF NOT EXISTS promo_codes (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  code VARCHAR(64) NOT NULL UNIQUE,
  description TEXT,
  discount_type VARCHAR(20) NOT NULL CHECK (discount_type IN ('percentage', 'fixed')),
  discount_amount NUMERIC(12, 2) NOT NULL,
  max_discount_paisa BIGINT,
  min_order_value_paisa BIGINT NOT NULL DEFAULT 0,
  min_passenger_count INTEGER NOT NULL DEFAULT 1,
  max_uses_total INTEGER,
  max_uses_per_user INTEGER NOT NULL DEFAULT 1,
  applicable_user_type VARCHAR(20) NOT NULL DEFAULT 'all' CHECK (applicable_user_type IN ('all', 'new', 'existing')),
  applicable_agencies JSONB NOT NULL DEFAULT '[]'::jsonb,
  applicable_services JSONB NOT NULL DEFAULT '[]'::jsonb,
  applicable_destinations JSONB NOT NULL DEFAULT '[]'::jsonb,
  applicable_countries JSONB NOT NULL DEFAULT '[]'::jsonb,
  applicable_payment_methods JSONB NOT NULL DEFAULT '[]'::jsonb,
  stacking_allowed BOOLEAN NOT NULL DEFAULT FALSE,
  max_stack_count INTEGER NOT NULL DEFAULT 1,
  starts_at TIMESTAMP WITH TIME ZONE NOT NULL,
  expires_at TIMESTAMP WITH TIME ZONE,
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  created_by UUID,
  redeemed_count INTEGER NOT NULL DEFAULT 0,
  campaign_id UUID REFERENCES marketing_campaigns(id) ON DELETE SET NULL,
  created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
  updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_promo_codes_code ON promo_codes(code);
CREATE INDEX IF NOT EXISTS ix_promo_codes_is_active ON promo_codes(is_active);
CREATE INDEX IF NOT EXISTS ix_promo_codes_expires_at ON promo_codes(expires_at);
CREATE INDEX IF NOT EXISTS ix_promo_codes_campaign_id ON promo_codes(campaign_id);

CREATE TABLE IF NOT EXISTS coupon_redemptions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  promo_code_id UUID NOT NULL REFERENCES promo_codes(id) ON DELETE CASCADE,
  campaign_id UUID REFERENCES marketing_campaigns(id) ON DELETE SET NULL,
  user_id UUID NOT NULL,
  booking_id UUID,
  ride_request_id UUID,
  discount_paisa BIGINT NOT NULL DEFAULT 0 CHECK (discount_paisa >= 0),
  stack_group_id UUID,
  redeemed_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_coupon_redemptions_promo_code_id ON coupon_redemptions(promo_code_id);
CREATE INDEX IF NOT EXISTS ix_coupon_redemptions_user_id ON coupon_redemptions(user_id);
CREATE INDEX IF NOT EXISTS ix_coupon_redemptions_redeemed_at ON coupon_redemptions(redeemed_at);
CREATE INDEX IF NOT EXISTS ix_coupon_redemptions_stack_group_id ON coupon_redemptions(stack_group_id);

-- RLS: only admins manage coupons/campaigns; users can read active promo codes
ALTER TABLE marketing_campaigns ENABLE ROW LEVEL SECURITY;
ALTER TABLE promo_codes ENABLE ROW LEVEL SECURITY;
ALTER TABLE coupon_redemptions ENABLE ROW LEVEL SECURITY;

CREATE POLICY marketing_campaigns_admin_all ON marketing_campaigns
  USING (EXISTS (SELECT 1 FROM admin_users WHERE admin_users.user_id = auth.uid() AND admin_users.role = 'super_admin'::admin_role));

CREATE POLICY promo_codes_admin_all ON promo_codes
  USING (EXISTS (SELECT 1 FROM admin_users WHERE admin_users.user_id = auth.uid() AND admin_users.role = 'super_admin'::admin_role));

CREATE POLICY promo_codes_public_read_active ON promo_codes FOR SELECT
  USING (is_active = TRUE AND starts_at <= NOW() AND (expires_at IS NULL OR expires_at > NOW()));

CREATE POLICY coupon_redemptions_admin_all ON coupon_redemptions
  USING (EXISTS (SELECT 1 FROM admin_users WHERE admin_users.user_id = auth.uid() AND admin_users.role = 'super_admin'::admin_role));

-- ============================================================================
-- END OF COUPONS MIGRATION
-- ============================================================================
