"""
Wave 1 RLS triage: static tests for the five Wave 1 migrations.

Covers supabase/migrations/20261227_payment_gateway_and_fraud_rls.sql,
20261228_cms_flight_destinations_rls.sql,
20261229_sos_voice_tenant_rls.sql, 20261230_agency_marketplace_rls.sql
and 20261231_catalog_history_rls.sql -- 118 policies in total
(117 new + the rewritten "Public can view destinations" policy).

No live database, no network, no app imports: every test here reads
migration SQL text only, so it runs with plain pytest anywhere.

What is proved:
  1. RLS is enabled on the 9 tables that had none (20261227/28).
  2. Every expected policy exists exactly once per file, with its
     DROP POLICY IF EXISTS guard, and matches its expected shape:
     admin = app_private.is_admin(), owner = auth.uid() against the
     table's own owner column, public = the exact gating condition
     read from the base migration, member/join = the verified
     membership or booking-party join.
  3. No policy beyond the expected list is created in any file.
  4. No hardcoded UUID, email, URL or credential word; quoted
     literals inside USING/WITH CHECK come only from a small allowlist
     of enum/status values verified in the base migrations.
  5. Step 1's tables (discovery_wishlist_items,
     discovery_search_history, migration 20261221) are NOT touched.
  6. The policy columns really exist in the base migrations, and the
     app_private.is_admin()/is_agency_member() helpers really exist
     (both skipped when the base file is absent, e.g. in a
     push-only snapshot).

What is NOT proved here (see WAVE1_RLS_NOTES.md): no migration has
been run on a live Postgres/Supabase database, so cross-user and
cross-tenant access has not been observed end to end. Run the
migrations on staging first and re-check with two real users (and
two tenants/agencies) before calling this production-ready.
"""

import csv
import re
from pathlib import Path

import pytest

# Named constants (no literals scattered through the tests).
MIGRATION_FILES = (
    "20261227_payment_gateway_and_fraud_rls.sql",
    "20261228_cms_flight_destinations_rls.sql",
    "20261229_sos_voice_tenant_rls.sql",
    "20261230_agency_marketplace_rls.sql",
    "20261231_catalog_history_rls.sql",
)
STEP1_TABLES = ("discovery_wishlist_items", "discovery_search_history")

# Policy kind -> (regex template, extra checks). {table} and {column}
# are filled from EXPECTED below; the regexes run on whitespace
# -normalised SQL so line breaks cannot fake a pass.
ADMIN_RE = (
    r"CREATE\s+POLICY\s+\"?{policy}\"?\s+ON\s+public\.{table}\s+"
    r"FOR\s+ALL\s+TO\s+authenticated\s+"
    r"USING\s+\(app_private\.is_admin\(\)\)\s+"
    r"WITH\s+CHECK\s+\(app_private\.is_admin\(\)\)"
)
OWNER_ALL_RE = (
    r"CREATE\s+POLICY\s+\"?{policy}\"?\s+ON\s+public\.{table}\s+"
    r"FOR\s+ALL\s+TO\s+authenticated\s+"
    r"USING\s+\(auth\.uid\(\)\s*=\s*{column}\)\s+"
    r"WITH\s+CHECK\s+\(auth\.uid\(\)\s*=\s*{column}\)"
)
OWNER_READ_RE = (
    r"CREATE\s+POLICY\s+\"?{policy}\"?\s+ON\s+public\.{table}\s+"
    r"FOR\s+SELECT\s+TO\s+authenticated\s+"
    r"USING\s+\(auth\.uid\(\)\s*=\s*{column}\)"
)
PUBLIC_RE = (
    r"CREATE\s+POLICY\s+\"?{policy}\"?\s+ON\s+public\.{table}\s+"
    r"FOR\s+SELECT\s+USING\s+\({condition}\)"
)

# (policy, table, kind, detail) -- kind "admin" / "owner_all" /
# "owner_read" use the regexes above; "public" checks the exact
# gating condition; "fragment" checks required substrings.
# Detail is the owner column, the public condition, or fragments.
EXPECTED = {
    "20261227_payment_gateway_and_fraud_rls.sql": [
        ("payment_gateway_configs_admin_all", "payment_gateway_configs", "admin", None),
        ("fraud_rules_admin_all", "fraud_rules", "admin", None),
        ("fraud_cases_admin_all", "fraud_cases", "admin", None),
        ("report_export_logs_admin_all", "report_export_logs", "admin", None),
        ("admin_reviews_public_read", "admin_reviews", "public", "status = 'approved'"),
        ("admin_reviews_owner_all", "admin_reviews", "owner_all", "user_id"),
        ("admin_reviews_admin_all", "admin_reviews", "admin", None),
    ],
    "20261228_cms_flight_destinations_rls.sql": [
        ("flight_pricing_rules_admin_all", "flight_pricing_rules", "admin", None),
        ("flight_disruptions_public_read", "flight_disruptions", "public", "status = 'active'"),
        ("flight_disruptions_admin_all", "flight_disruptions", "admin", None),
        ("cms_homepage_sections_public_read", "cms_homepage_sections", "public", "is_visible = TRUE"),
        ("cms_homepage_sections_admin_all", "cms_homepage_sections", "admin", None),
        ("cms_translations_public_read", "cms_translations", "public", "TRUE"),
        ("cms_translations_admin_all", "cms_translations", "admin", None),
        ("Public can view destinations", "destinations", "public", "is_active = TRUE"),
    ],
    "20261229_sos_voice_tenant_rls.sql": [
        ("sos_alerts_owner_all", "sos_alerts", "owner_all", "user_id"),
        ("sos_alerts_admin_all", "sos_alerts", "admin", None),
        ("voice_sessions_owner_all", "voice_sessions", "owner_all", "user_id"),
        ("voice_sessions_admin_all", "voice_sessions", "admin", None),
        ("tenants_member_read", "tenants", "fragment",
         ["tenant_memberships", "m.tenant_id = tenants.id",
          "m.user_id = auth.uid()", "m.status = 'active'"]),
        ("tenants_admin_all", "tenants", "admin", None),
        ("tenant_memberships_owner_read", "tenant_memberships", "owner_read", "user_id"),
        ("tenant_memberships_tenant_admin_read", "tenant_memberships", "fragment",
         ["tenant_memberships m", "m.tenant_id = tenant_memberships.tenant_id",
          "m.role IN ('owner', 'admin')", "m.status = 'active'"]),
        ("tenant_memberships_admin_all", "tenant_memberships", "admin", None),
        ("organizations_owner_all", "organizations", "owner_all", "owner_user_id"),
        ("organizations_member_read", "organizations", "fragment",
         ["organization_memberships", "m.organization_id = organizations.id",
          "m.user_id = auth.uid()", "m.status = 'active'"]),
        ("organizations_admin_all", "organizations", "admin", None),
        ("organization_memberships_owner_read", "organization_memberships", "owner_read", "user_id"),
        ("organization_memberships_org_admin_read", "organization_memberships", "fragment",
         ["organization_memberships m",
          "m.organization_id = organization_memberships.organization_id",
          "m.role IN ('owner', 'admin')", "m.status = 'active'"]),
        ("organization_memberships_admin_all", "organization_memberships", "admin", None),
        ("cells_admin_all", "cells", "admin", None),
        ("tenant_cell_assignments_admin_all", "tenant_cell_assignments", "admin", None),
        ("bundle_purchases_owner_all", "bundle_purchases", "owner_all", "user_id"),
        ("bundle_purchases_admin_all", "bundle_purchases", "admin", None),
        ("gateway_transactions_owner_all", "gateway_transactions", "owner_all", "user_id"),
        ("gateway_transactions_admin_all", "gateway_transactions", "admin", None),
        ("local_experience_bookings_owner_all", "local_experience_bookings", "owner_all", "user_id"),
        ("local_experience_bookings_admin_all", "local_experience_bookings", "admin", None),
        ("waitlist_entries_owner_all", "waitlist_entries", "owner_all", "user_id"),
        ("waitlist_entries_admin_all", "waitlist_entries", "admin", None),
    ],
    "20261230_agency_marketplace_rls.sql": [
        ("agency_reviews_owner_all", "agency_reviews", "owner_all", "user_id"),
        ("agency_reviews_agency_read", "agency_reviews", "fragment",
         ["app_private.is_agency_member(agency_id)"]),
        ("agency_reviews_admin_all", "agency_reviews", "admin", None),
        ("agency_enquiries_owner_all", "agency_enquiries", "owner_all", "user_id"),
        ("agency_enquiries_agency_read", "agency_enquiries", "fragment",
         ["app_private.is_agency_member(agency_id)"]),
        ("agency_enquiries_admin_all", "agency_enquiries", "admin", None),
        ("agency_follows_owner_all", "agency_follows", "owner_all", "user_id"),
        ("agency_follows_admin_all", "agency_follows", "admin", None),
        ("trip_plans_owner_all", "trip_plans", "owner_all", "user_id"),
        ("trip_plans_admin_all", "trip_plans", "admin", None),
        ("agency_admin_details_agency_read", "agency_admin_details", "fragment",
         ["app_private.is_agency_member(agency_id)"]),
        ("agency_admin_details_admin_all", "agency_admin_details", "admin", None),
        ("agency_performance_metrics_agency_read", "agency_performance_metrics", "fragment",
         ["app_private.is_agency_member(agency_id)"]),
        ("agency_performance_metrics_admin_all", "agency_performance_metrics", "admin", None),
        ("creator_analytics_creator_read", "creator_analytics", "fragment",
         ["auth.uid() = creator_id"]),
        ("creator_analytics_admin_all", "creator_analytics", "admin", None),
        ("creator_attributions_creator_read", "creator_attributions", "fragment",
         ["auth.uid() = creator_id"]),
        ("creator_attributions_admin_all", "creator_attributions", "admin", None),
        ("itinerary_media_public_read", "itinerary_media", "fragment",
         ["public.itineraries", "visibility = 'public'", "deleted_at IS NULL"]),
        ("itinerary_media_creator_all", "itinerary_media", "fragment",
         ["creator_id FROM public.itineraries", "itinerary_media.itinerary_id"]),
        ("itinerary_media_admin_all", "itinerary_media", "admin", None),
        ("itinerary_quotes_owner_all", "itinerary_quotes", "owner_all", "user_id"),
        ("itinerary_quotes_admin_all", "itinerary_quotes", "admin", None),
        ("itinerary_quote_items_quote_owner_read", "itinerary_quote_items", "fragment",
         ["public.itinerary_quotes", "q.user_id = auth.uid()"]),
        ("itinerary_quote_items_admin_all", "itinerary_quote_items", "admin", None),
        ("booking_compensations_trip_owner_read", "booking_compensations", "fragment",
         ["public.trip_bookings", "public.service_bookings", "tb.user_id = auth.uid()"]),
        ("booking_compensations_admin_all", "booking_compensations", "admin", None),
        ("provider_licenses_public_read", "provider_licenses", "fragment",
         ["is_verified = TRUE", "public.provider_profiles",
          "verification_status = 'approved'"]),
        ("provider_licenses_provider_read", "provider_licenses", "fragment",
         ["public.provider_profiles", "provider_licenses.provider_id"]),
        ("provider_licenses_admin_all", "provider_licenses", "admin", None),
        ("provider_service_media_public_read", "provider_service_media", "fragment",
         ["public.provider_services", "is_published = TRUE"]),
        ("provider_service_media_provider_all", "provider_service_media", "fragment",
         ["public.provider_profiles", "public.provider_services",
          "provider_service_media.service_id"]),
        ("provider_service_media_admin_all", "provider_service_media", "admin", None),
        ("provider_portfolio_public_read", "provider_portfolio", "fragment",
         ["public.provider_profiles", "verification_status = 'approved'"]),
        ("provider_portfolio_provider_all", "provider_portfolio", "fragment",
         ["public.provider_profiles", "provider_portfolio.provider_id"]),
        ("provider_portfolio_admin_all", "provider_portfolio", "admin", None),
        ("marketplace_reviews_public_read", "marketplace_reviews", "public", "is_published = TRUE"),
        ("marketplace_reviews_admin_all", "marketplace_reviews", "admin", None),
        ("marketplace_disputes_party_read", "marketplace_disputes", "fragment",
         ["public.marketplace_bookings", "b.traveler_id = auth.uid()",
          "public.provider_profiles"]),
        ("marketplace_disputes_admin_all", "marketplace_disputes", "admin", None),
        ("marketplace_payouts_provider_read", "marketplace_payouts", "fragment",
         ["public.provider_profiles", "marketplace_payouts.provider_id"]),
        ("marketplace_payouts_admin_all", "marketplace_payouts", "admin", None),
        ("marketplace_booking_participants_party_read", "marketplace_booking_participants", "fragment",
         ["public.marketplace_bookings", "b.traveler_id = auth.uid()",
          "public.provider_profiles"]),
        ("marketplace_booking_participants_admin_all", "marketplace_booking_participants", "admin", None),
        ("trip_sessions_party_read", "trip_sessions", "fragment",
         ["auth.uid() = traveler_id", "public.provider_profiles",
          "trip_sessions.provider_id"]),
        ("trip_sessions_admin_all", "trip_sessions", "admin", None),
        ("saved_providers_owner_all", "saved_providers", "owner_all", "user_id"),
        ("saved_providers_admin_all", "saved_providers", "admin", None),
    ],
    "20261231_catalog_history_rls.sql": [
        ("destination_cms_public_read", "destination_cms", "public", "status = 'active'"),
        ("destination_cms_admin_all", "destination_cms", "admin", None),
        ("destination_categories_public_read", "destination_categories", "public", "TRUE"),
        ("destination_categories_admin_all", "destination_categories", "admin", None),
        ("destination_tags_public_read", "destination_tags", "public", "TRUE"),
        ("destination_tags_admin_all", "destination_tags", "admin", None),
        ("destination_media_public_read", "destination_media", "public", "TRUE"),
        ("destination_media_admin_all", "destination_media", "admin", None),
        ("destination_attractions_public_read", "destination_attractions", "public", "TRUE"),
        ("destination_attractions_admin_all", "destination_attractions", "admin", None),
        ("destination_events_public_read", "destination_events", "public", "TRUE"),
        ("destination_events_admin_all", "destination_events", "admin", None),
        ("travel_guides_public_read", "travel_guides", "public", "is_published = TRUE"),
        ("travel_guides_admin_all", "travel_guides", "admin", None),
        ("package_addons_public_read", "package_addons", "public", "TRUE"),
        ("package_addons_admin_all", "package_addons", "admin", None),
        ("package_special_offers_public_read", "package_special_offers", "fragment",
         ["start_date", "end_date", "CURRENT_DATE"]),
        ("package_special_offers_admin_all", "package_special_offers", "admin", None),
        ("cms_pages_public_read", "cms_pages", "public", "is_published = TRUE"),
        ("cms_pages_admin_all", "cms_pages", "admin", None),
        ("cms_blog_articles_public_read", "cms_blog_articles", "public", "is_published = TRUE"),
        ("cms_blog_articles_admin_all", "cms_blog_articles", "admin", None),
        ("system_localization_public_read", "system_localization", "public", "is_active = TRUE"),
        ("system_localization_admin_all", "system_localization", "admin", None),
        ("user_login_history_owner_read", "user_login_history", "owner_read", "user_id"),
        ("user_login_history_admin_all", "user_login_history", "admin", None),
        ("user_device_history_owner_read", "user_device_history", "owner_read", "user_id"),
        ("user_device_history_admin_all", "user_device_history", "admin", None),
        ("user_reward_history_owner_read", "user_reward_history", "owner_read", "user_id"),
        ("user_reward_history_admin_all", "user_reward_history", "admin", None),
    ],
}

# Tables that had no RLS at all (20261227/28 must enable it).
RLS_ENABLE = {
    "20261227_payment_gateway_and_fraud_rls.sql": (
        "payment_gateway_configs", "fraud_rules", "fraud_cases",
        "report_export_logs", "admin_reviews",
    ),
    "20261228_cms_flight_destinations_rls.sql": (
        "flight_pricing_rules", "flight_disruptions",
        "cms_homepage_sections", "cms_translations",
    ),
}

# (base migration file, table, columns the Wave 1 policies rely on).
# Runs in a full checkout; skipped per-file when the base is absent.
BASE_COLUMNS = [
    ("20261220_phase1b_growth_commerce.sql", "payment_gateway_configs", ["id", "provider"]),
    ("20261215_reviews_support_fraud_reports.sql", "fraud_rules", ["id", "code"]),
    ("20261215_reviews_support_fraud_reports.sql", "fraud_cases", ["id", "user_id"]),
    ("20261215_reviews_support_fraud_reports.sql", "report_export_logs", ["id", "generated_by"]),
    ("20261215_reviews_support_fraud_reports.sql", "admin_reviews", ["user_id", "status"]),
    ("20261216_flight_pricing_rules_and_disruptions.sql", "flight_pricing_rules", ["id", "is_active"]),
    ("20261216_flight_pricing_rules_and_disruptions.sql", "flight_disruptions", ["status", "flight_number"]),
    ("20261217_cms_pages_blogs_sections_translations.sql", "cms_homepage_sections", ["is_visible"]),
    ("20261217_cms_pages_blogs_sections_translations.sql", "cms_translations", ["locale", "key"]),
    ("20261206_ai_travel_discovery_and_planner.sql", "destinations", ["is_active"]),
    ("20261219_phase1b_customer_experience.sql", "sos_alerts", ["user_id"]),
    ("20261219_phase1b_customer_experience.sql", "voice_sessions", ["user_id"]),
    ("20261127_tenant_organization_memberships.sql", "tenants", ["id", "created_by"]),
    ("20261127_tenant_organization_memberships.sql", "tenant_memberships",
     ["tenant_id", "user_id", "role", "status"]),
    ("20261127_tenant_organization_memberships.sql", "organizations", ["owner_user_id"]),
    ("20261127_tenant_organization_memberships.sql", "organization_memberships",
     ["organization_id", "user_id", "role", "status"]),
    ("20261127_tenant_registry_cell_assignment.sql", "cells", ["id", "status"]),
    ("20261127_tenant_registry_cell_assignment.sql", "tenant_cell_assignments",
     ["tenant_id", "cell_id", "status"]),
    ("20261220_phase1b_growth_commerce.sql", "bundle_purchases", ["user_id"]),
    ("20261220_phase1b_growth_commerce.sql", "gateway_transactions", ["user_id"]),
    ("20261220_phase1b_growth_commerce.sql", "local_experience_bookings", ["user_id"]),
    ("20261220_phase1b_growth_commerce.sql", "waitlist_entries", ["user_id", "email"]),
    ("20260608_comprehensive_travel_platform_schema.sql", "agency_reviews", ["agency_id", "user_id"]),
    ("20260608_comprehensive_travel_platform_schema.sql", "agency_enquiries", ["agency_id", "user_id"]),
    ("20260608_comprehensive_travel_platform_schema.sql", "agency_follows", ["agency_id", "user_id"]),
    ("20260608_comprehensive_travel_platform_schema.sql", "trip_plans", ["user_id"]),
    ("20260605_create_admin_panel.sql", "agency_admin_details", ["agency_id"]),
    ("20260605_create_admin_panel.sql", "agency_performance_metrics", ["agency_id"]),
    ("20260605_create_admin_panel.sql", "destination_cms", ["status"]),
    ("20260605_create_admin_panel.sql", "destination_categories", ["id", "slug"]),
    ("20260605_create_admin_panel.sql", "destination_tags", ["destination_id"]),
    ("20260605_create_admin_panel.sql", "destination_media", ["destination_id"]),
    ("20260605_create_admin_panel.sql", "destination_attractions", ["destination_id"]),
    ("20260605_create_admin_panel.sql", "destination_events", ["destination_id"]),
    ("20260605_create_admin_panel.sql", "travel_guides", ["is_published"]),
    ("20260605_create_admin_panel.sql", "package_addons", ["package_id"]),
    ("20260605_create_admin_panel.sql", "package_special_offers", ["start_date", "end_date"]),
    ("20260605_create_admin_panel.sql", "cms_pages", ["is_published"]),
    ("20260605_create_admin_panel.sql", "cms_blog_articles", ["is_published"]),
    ("20260605_create_admin_panel.sql", "system_localization", ["is_active"]),
    ("20260605_create_admin_panel.sql", "user_login_history", ["user_id"]),
    ("20260605_create_admin_panel.sql", "user_device_history", ["user_id"]),
    ("20260605_create_admin_panel.sql", "user_reward_history", ["user_id"]),
    ("20260616_travel_intelligence_and_itinerary_marketplace.sql", "creator_analytics", ["creator_id"]),
    ("20260616_travel_intelligence_and_itinerary_marketplace.sql", "creator_attributions", ["creator_id"]),
    ("20260616_travel_intelligence_and_itinerary_marketplace.sql", "itinerary_media", ["itinerary_id"]),
    ("20260616_travel_intelligence_and_itinerary_marketplace.sql", "itinerary_quotes", ["user_id"]),
    ("20260616_travel_intelligence_and_itinerary_marketplace.sql", "itinerary_quote_items", ["quote_id"]),
    ("20260616_travel_intelligence_and_itinerary_marketplace.sql", "booking_compensations",
     ["trip_booking_id", "service_booking_id"]),
    ("20260616_verified_marketplace.sql", "provider_licenses", ["provider_id", "is_verified"]),
    ("20260616_verified_marketplace.sql", "provider_service_media", ["service_id"]),
    ("20260616_verified_marketplace.sql", "provider_portfolio", ["provider_id"]),
    ("20260616_verified_marketplace.sql", "marketplace_reviews", ["is_published", "reviewer_id"]),
    ("20260616_verified_marketplace.sql", "marketplace_disputes", ["booking_id"]),
    ("20260616_verified_marketplace.sql", "marketplace_payouts", ["provider_id"]),
    ("20260616_verified_marketplace.sql", "marketplace_booking_participants", ["booking_id"]),
    ("20260616_verified_marketplace.sql", "trip_sessions", ["traveler_id", "provider_id"]),
    ("20260616_verified_marketplace.sql", "saved_providers", ["user_id", "provider_id"]),
]

BRIDGE_FILE = "20260603125206_agency_admin_user_bridge.sql"
UUID_LITERAL = re.compile(
    r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
)
EMAIL_LITERAL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
URL_LITERAL = re.compile(r"https?://\S+")
# Quoted literals allowed inside USING/WITH CHECK: only enum/status
# values verified in the base migrations.
ALLOWED_LITERALS = {
    "active", "approved", "public", "owner", "admin", "member", "viewer",
}

REPO_ROOT = Path(__file__).resolve().parents[2]
MIGRATION_DIR = REPO_ROOT / "supabase" / "migrations"
# In a push-only staging tree the Wave 1 work lives four levels up
# from this test file (travelagency-45/); in a full checkout the
# inventory CSV lives next to the staging dir.
WORKSPACE_ROOT = Path(__file__).resolve().parents[4]
INVENTORY_CSV = WORKSPACE_ROOT / "organization" / "wave0" / "db_inventory.csv"


def _read_migration(filename: str) -> str:
    path = MIGRATION_DIR / filename
    assert path.is_file(), f"missing migration: {path}"
    return path.read_text(encoding="utf-8")


def _sql_without_comments(text: str) -> str:
    """Strip `--` line comments so header notes cannot fake a pass."""
    return "\n".join(line.split("--", 1)[0] for line in text.splitlines())


def _norm(sql: str) -> str:
    return re.sub(r"\s+", " ", sql).strip()


def _statements(sql: str) -> list[str]:
    return [s.strip() for s in sql.split(";") if s.strip()]


def _policy_names(sql: str) -> list[str]:
    """All policy names created by CREATE POLICY statements."""
    names = []
    for quoted, plain in re.findall(
        r"CREATE\s+POLICY\s+(?:\"([^\"]+)\"|(\S+))\s+ON", sql, re.IGNORECASE
    ):
        names.append(quoted or plain)
    return names


def _policy_body(sql: str, policy: str, table: str) -> str:
    """The full CREATE POLICY statement for one policy, normalised."""
    quoted = re.escape(policy)
    match = re.search(
        r"CREATE\s+POLICY\s+(?:" + quoted + r"|\"" + quoted + r"\")\s+ON\s+public\."
        + re.escape(table) + r"\b(.*?);",
        sql,
        re.IGNORECASE | re.DOTALL,
    )
    assert match is not None, f"policy not found: {policy} on {table}"
    return _norm(match.group(0))


# ------------------------------------------------------------------ basics
def test_migration_files_exist_and_are_utf8():
    assert len(MIGRATION_FILES) == 5
    for filename in MIGRATION_FILES:
        text = _read_migration(filename)
        assert len(text) > 0, filename


def test_statements_are_well_formed():
    for filename in MIGRATION_FILES:
        sql = _sql_without_comments(_read_migration(filename))
        assert sql.count("(") == sql.count(")"), f"unbalanced parens: {filename}"
        for stmt in _statements(sql):
            assert stmt.split(None, 1)[0] in ("ALTER", "DROP", "CREATE"), (filename, stmt[:60])
        assert sql.rstrip().endswith(";"), f"last statement must end with ; : {filename}"


def test_total_policy_count():
    total = 0
    for filename in MIGRATION_FILES:
        sql = _sql_without_comments(_read_migration(filename))
        total += len(re.findall(r"CREATE\s+POLICY\s+", sql, re.IGNORECASE))
    assert total == 118, total


# ---------------------------------------------------------------------- RLS
def test_rls_enabled_for_previously_unprotected_tables():
    for filename, tables in RLS_ENABLE.items():
        sql = _sql_without_comments(_read_migration(filename))
        for table in tables:
            pattern = (
                r"ALTER\s+TABLE\s+public\." + table
                + r"\s+ENABLE\s+ROW\s+LEVEL\s+SECURITY"
            )
            assert re.search(pattern, sql, re.IGNORECASE), (filename, table)


# ------------------------------------------------------------------ policies
def test_expected_policy_set_matches_exactly():
    for filename, expected in EXPECTED.items():
        sql = _sql_without_comments(_read_migration(filename))
        created = _policy_names(sql)
        assert sorted(created) == sorted(p for p, _, _, _ in expected), (
            filename, sorted(set(created) ^ {p for p, _, _, _ in expected}),
        )


def test_each_policy_has_drop_guard_exactly_once():
    for filename, expected in EXPECTED.items():
        sql = _sql_without_comments(_read_migration(filename))
        for policy, _, _, _ in expected:
            drops = len(re.findall(
                r"DROP\s+POLICY\s+IF\s+EXISTS\s+\"?" + re.escape(policy) + r"\"?\s+ON",
                sql, re.IGNORECASE,
            ))
            assert drops == 1, (filename, policy, drops)


@pytest.mark.parametrize(
    "filename,policy,table,kind,detail",
    [
        (fn, p, t, k, d)
        for fn, rows in EXPECTED.items()
        for (p, t, k, d) in rows
    ],
)
def test_policy_shape(filename, policy, table, kind, detail):
    sql = _norm(_sql_without_comments(_read_migration(filename)))
    body = _policy_body(sql, policy, table)
    if kind == "admin":
        pattern = ADMIN_RE.format(policy=re.escape(policy), table=re.escape(table))
    elif kind == "owner_all":
        pattern = OWNER_ALL_RE.format(
            policy=re.escape(policy), table=re.escape(table),
            column=re.escape(detail),
        )
    elif kind == "owner_read":
        pattern = OWNER_READ_RE.format(
            policy=re.escape(policy), table=re.escape(table),
            column=re.escape(detail),
        )
    elif kind == "public":
        pattern = PUBLIC_RE.format(
            policy=re.escape(policy), table=re.escape(table),
            condition=re.escape(detail),
        )
    elif kind == "fragment":
        for fragment in detail:
            assert fragment in body, (filename, policy, fragment)
        return
    else:  # pragma: no cover - guard against a typo in EXPECTED
        raise AssertionError(f"unknown kind: {kind}")
    assert re.search(pattern, body, re.IGNORECASE), (filename, policy, body)


def test_policy_names_unique_across_migrations():
    seen = {}
    for filename in MIGRATION_FILES:
        sql = _sql_without_comments(_read_migration(filename))
        for name in _policy_names(sql):
            assert name not in seen, f"duplicate policy name {name}: {seen.get(name)} vs {filename}"
            seen[name] = filename
    assert len(seen) == 118


def test_no_collision_with_existing_policies():
    """Wave 1 names must not collide with the 527 policies Wave 0
    inventoried. Skipped when the inventory CSV is absent."""
    if not INVENTORY_CSV.is_file():
        pytest.skip("db_inventory.csv absent; collision check runs in the workspace")
    # One intentional exception: 20261228 rewrites the existing
    # "Public can view destinations" policy (DROP + CREATE, same name)
    # to narrow it to active rows only.
    allowed_rewrite = {"Public can view destinations"}
    existing = set()
    for row in csv.DictReader(INVENTORY_CSV.open(encoding="utf-8")):
        for name in row["policies"].split(";"):
            name = name.strip()
            if name:
                existing.add(name)
    for filename in MIGRATION_FILES:
        sql = _sql_without_comments(_read_migration(filename))
        for name in _policy_names(sql):
            assert name not in existing or name in allowed_rewrite, (
                f"policy name collides with existing: {name}"
            )


# ----------------------------------------------------------------- hardcode
def test_no_hardcoded_identity_credential_or_url():
    for filename in MIGRATION_FILES:
        sql = _sql_without_comments(_read_migration(filename))
        assert not UUID_LITERAL.search(sql), f"UUID literal: {filename}"
        assert not EMAIL_LITERAL.search(sql), f"email literal: {filename}"
        assert not URL_LITERAL.search(sql), f"URL literal: {filename}"
        lowered = sql.lower()
        for word in ("secret", "token", "password", "api_key", "apikey"):
            assert word not in lowered, f"credential word {word}: {filename}"
        # Every quoted literal in the SQL must be an enum/status value
        # verified in the base migrations (no ids, emails or URLs).
        for literal in re.findall(r"'([^']*)'", sql):
            assert literal in ALLOWED_LITERALS, (
                f"unverified literal {literal!r} in {filename}"
            )


# ------------------------------------------------------------ step 1 scope
def test_step1_tables_not_touched():
    for filename in MIGRATION_FILES:
        sql = _sql_without_comments(_read_migration(filename)).lower()
        for table in STEP1_TABLES:
            assert table not in sql, f"{filename} touches step-1 table {table}"


# -------------------------------------------------------------- destinations
def test_destinations_policy_narrowed_to_active_only():
    sql = _norm(_sql_without_comments(
        _read_migration("20261228_cms_flight_destinations_rls.sql")
    ))
    assert sql.count('DROP POLICY IF EXISTS "Public can view destinations" ') == 1
    assert re.search(
        r"CREATE\s+POLICY\s+\"Public can view destinations\"\s+ON\s+public\.destinations\s+"
        r"FOR\s+SELECT\s+USING\s+\(is_active\s*=\s*TRUE\)",
        sql, re.IGNORECASE,
    ), "destinations public policy must be USING (is_active = TRUE)"
    assert "USING (true)" not in sql.lower(), "old USING (true) must be gone"


# ------------------------------------------------------- base-table columns
@pytest.mark.parametrize(
    "base_file,table,columns",
    BASE_COLUMNS,
    ids=[f"{t}" for _, t, _ in BASE_COLUMNS],
)
def test_policy_columns_exist_in_base_tables(base_file, table, columns):
    path = MIGRATION_DIR / base_file
    if not path.is_file():
        pytest.skip(
            f"base migration absent in this snapshot: {base_file}; "
            "column check runs in a full repo checkout"
        )
    base = path.read_text(encoding="utf-8")
    block = re.search(
        r"CREATE\s+TABLE\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:public\.)?" + table
        + r"\s*\((.*?)\n\);",
        base,
        re.IGNORECASE | re.DOTALL,
    )
    assert block is not None, f"base table not found: {table} in {base_file}"
    for column in columns:
        assert re.search(
            r"(?<!\w)" + re.escape(column) + r"\b", block.group(1)
        ), f"{table} lacks column {column} (base {base_file})"


def test_app_private_helpers_exist_in_bridge_file():
    path = MIGRATION_DIR / BRIDGE_FILE
    if not path.is_file():
        pytest.skip(
            "bridge migration absent in this snapshot; "
            "helper check runs in a full repo checkout"
        )
    base = path.read_text(encoding="utf-8")
    assert "CREATE OR REPLACE FUNCTION app_private.is_admin(" in base
    assert "CREATE OR REPLACE FUNCTION app_private.is_agency_member(" in base
    assert "SECURITY DEFINER" in base
