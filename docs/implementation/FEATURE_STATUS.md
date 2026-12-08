# FEATURE_STATUS — ShopnoJatra 45 Features

Base: `feature/group-corporate-and-analytics` @ `376bfb14`. This branch: `feature/shopnojatra-45-features`.
Status verified from code/tests run by the workers, not from filenames alone. Live Postgres, live gateways and live providers were NOT available, so those parts are marked BLOCKED.

## Already done before this work (base branch)
- Group & corporate travel + agency analytics: COMPLETE (locally verified, pushed as 376bfb14).

## Phase 0 — Production foundation
- Server-side pricing, exact-amount payment verification, quote expiry/atomic redeem, idempotent webhooks (claim-first), ledger dedupe, UNIQUE idempotency backstop, owner-cannot-confirm, duplicate dispatch route removed, webhook secrets required in production: COMPLETE (locally) — 14 new tests passed, full suite 382 passed in worker run.
- Live gateway re-query (bKash/Nagad/SSLCommerz/Stripe/Rocket): BLOCKED_EXTERNAL_DEPENDENCY — interface + FakeGatewayVerifier only, LiveGatewayVerifier raises GatewayVerificationBlocked.
- Live Postgres migration run + live RLS verification: BLOCKED — no live DB access; migration includes manual duplicate-check queries, run on staging first.
- Mobile bookingStore still sends client-calculated price (server ignores it): PARTIALLY_IMPLEMENTED — backend fixed, mobile quote flow still to do.

## Phase 1 — Customer app (1–12)
1. Price prediction & drop alerts: COMPLETE (locally) — moving-average/seasonal baseline only, never a guaranteed prediction; 10/10 new tests in phase1a suite.
2. Multi-city planner: COMPLETE (locally).
3. Live trip tracking: PARTIALLY_IMPLEMENTED — adapter + mock + dedup done; live provider BLOCKED (no credentials, FlightAware adapter slot marked).
4. Offline mode: COMPLETE (locally) — encrypted vault, sync/version; live booking offline is explicitly refused.
5. Document wallet: COMPLETE (locally) — metadata only, HMAC signed URLs, audit without numbers/content.
6. Currency & expenses: COMPLETE (locally) — Decimal/integer paisa, FX snapshot frozen.
7. Weather packing list: PARTIALLY_IMPLEMENTED — rules + mock done; live weather provider BLOCKED.
8. Virtual tours / 360: COMPLETE (locally) — sample media always labelled sample.
9. Reviews / ratings / stories: COMPLETE (locally) — verified-booking checked server-side.
10. Emergency assistance: PARTIALLY_IMPLEMENTED — 6 countries seeded with verified numbers (2026-12-08); all other countries BLOCKED.
11. Bangla voice assistant: PARTIALLY_IMPLEMENTED — STT/TTS interface + mock, keyword intents; sensitive actions always pending_approval; no Muse customer chatbot was built.
12. Inclusive travel: COMPLETE (locally) — verified vs unverified accessibility metadata separated.
- Phase 1a tests: 10/10 passed. Phase 1b tests: 15/15 passed. Regression: corporate-group 3/3, price-alerts + corporate 11/11 in worker runs.

## Phase 2–10 — partially covered in this push
13. Dynamic bundles: COMPLETE (locally) — server-side integer-paisa pricing.
14. Flash sales / promos: COMPLETE (locally) — server-side window + stock cap.
15. Specialised pages (Hajj/Umrah, honeymoon, etc.): NOT_IMPLEMENTED.
16. Advanced search/filtering: NOT_IMPLEMENTED (audit: existing search exists, advanced layer not verified as complete).
17. Advanced analytics & forecasting: PARTIALLY_IMPLEMENTED — deterministic linear-trend forecast on existing analytics; no ML accuracy claim.
18. Fraud detection: COMPLETE (locally) — 7 deterministic rules, manual review only, no auto-cancel/block.
19. SaaS subscription/billing/payout dashboard: NOT_IMPLEMENTED in this push (existing subscription code was audited, new dashboard not built).
20. Support tickets: COMPLETE (locally) — customer API on existing support_tickets + SLA/CSAT.
21. Group/corporate (Phase 4): COMPLETE — already in base branch, plus quote/contract extension NOT_IMPLEMENTED.
22. Referral/affiliate: NOT_IMPLEMENTED.
23. White-label portal: NOT_IMPLEMENTED.
24. Agency marketing tools: NOT_IMPLEMENTED.
25. Dynamic hotel pricing: NOT_IMPLEMENTED.
26. Check-in/check-out/housekeeping: NOT_IMPLEMENTED.
27. Lounge & ancillary services: NOT_IMPLEMENTED.
28. Payment gateways: PARTIALLY_IMPLEMENTED — adapter interface + mock only; NOT production-ready.
29. Insurance & eSIM: NOT_IMPLEMENTED.
30. Car rental & airport transfer: NOT_IMPLEMENTED.
31. Public API & webhooks: NOT_IMPLEMENTED.
32. Caching/rate-limit/performance: NOT_IMPLEMENTED in this push.
33. Ledger improvements: PARTIALLY_IMPLEMENTED — dedupe + UNIQUE backstop in Phase 0; full double-entry audit NOT_IMPLEMENTED here.
34. Data archiving/reporting: NOT_IMPLEMENTED.
35. Backup & restore: NOT_IMPLEMENTED (documented only in existing docs).
36. Bengali localisation: PARTIALLY_IMPLEMENTED — locale_strings bn/en + 12 seed strings, English fallback.
37. Accessibility: PARTIALLY_IMPLEMENTED — via Feature 12 metadata; full audit NOT_IMPLEMENTED.
38. Image/app performance: NOT_IMPLEMENTED.
39. Automated test coverage: PARTIALLY_IMPLEMENTED — 39 new tests across phase0/1a/1b, all passing locally; E2E/performance NOT_IMPLEMENTED.
40. Logging/monitoring/alerting: NOT_IMPLEMENTED in this push.
41. CI/CD & staging: NOT_IMPLEMENTED.
42. Local experiences marketplace: COMPLETE (locally).
43. Travel buddy/community: NOT_IMPLEMENTED.
44. Sustainable travel/carbon: NOT_IMPLEMENTED.
45. Waitlist: COMPLETE (locally).

## Not verified
- Live Postgres migration run, web-public full `tsc --noEmit` (node_modules missing in worker env), full E2E, live provider integrations. Run those on staging before calling this production-ready.
