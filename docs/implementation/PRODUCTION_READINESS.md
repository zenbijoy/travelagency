# PRODUCTION_READINESS

## What is ready to review (not production-approved)
- Phase 0 fixes, Phase 1 features 1–12, and the Phase 2–10 items listed in FEATURE_STATUS.md, all locally tested (see below). Branch: feature/shopnojatra-45-features, base 376bfb14.

## Tests run by workers (local, SQLite / in-memory where stated)
- Phase 0: 14 new tests passed; full suite 382 passed, 0 failed in worker run (was 378 passed + 3 failed before, the 3 were fake-transaction confirmation tests).
- Phase 1a: 10/10 new tests passed; regression 11/11.
- Phase 1b: 15/15 new tests passed; regression corporate-group 3/3.
- Python py_compile: all new backend files OK (re-checked on the merged staging copy).
- TypeScript: web-admin tsc clean in earlier work; phase1b api-client tsc passed; web-public full tsc was NOT run (node_modules missing in worker env).

## Must do before production
1. Run migrations 20261218_phase0_foundation, 20261219_phase1_customer_features_1_7, 20261219_phase1b_customer_experience, 20261220_phase1b_growth_commerce on a staging Postgres/Supabase DB and run the duplicate-check queries in the Phase 0 migration.
2. Run the full backend test suite + web-admin / web-public `tsc --noEmit` with node_modules installed.
3. Supply staging credentials for payment gateways, flight tracking and weather; re-run verification — do not enable live payments on mock adapters.
4. Verify RLS on the new tables in Supabase, and re-check the 20261206 migration tables (destinations, discovery_wishlist_items, discovery_search_history) flagged by the audit as lacking RLS.
5. Manual smoke test: web-admin /groups/corporate and /analytics/agency (existing), plus the new customer screens and web-public /trip-tools.
6. Review the audit's conflicting "GO / NO-GO" docs and agree a single production-readiness scorecard; do not ship on the old PHASE_5 "GO" claim alone.

## Known risks
- Live DB / gateway / provider verification is still blocked (see INTEGRATION_STATUS.md).
- Mobile bookingStore still sends client-calculated prices (server ignores them, but the mobile flow should move to quotes).
- Phase 1b note: admin_reviews unique index does not block duplicates when entity_id is NULL (Postgres NULL semantics) — service-level check recommended.
