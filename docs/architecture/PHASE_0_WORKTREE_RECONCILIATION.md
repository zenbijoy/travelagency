# ShopnoJatra — Phase 0 Working Tree Reconciliation & Stabilization Report

**Document Owner**: Antigravity (CTO, Chief Security Architect & Engineering Orchestrator)  
**Branch**: `integration/approved-baseline`  
**Latest Commit**: `eddf874` (`feat(web): complete zero-trust auth, accessible design system, and rider flow fixes`)  
**Assessment Baseline**: `NO-GO — NOT PRODUCTION READY`  
**Audit Date**: 2026-12-01  

---

## 1. Executive Summary & Preservation Mandate

Inspection of `git status -uall --short` on `integration/approved-baseline` reveals **146 uncommitted entries** (**64 modified**, **0 deleted**, **82 untracked**) spanning 5 distinct ownership zones (`Cline`, `Kilo Code`, `Copilot`, `Antigravity`, and `Preserved Mobile`).

### Critical Stabilization Findings
1. **Unverified Router Registrations (`backend/app/api/v1/router.py`)**: 7 new untracked endpoint modules are already wired into `api_v1_router`:
   - `channel_manager.py` (22 routes) — **P0 CRITICAL**: Zero `get_current_user` or hotel ownership checks on any route; actively called by `apps/web-hotel/src/services/pmsService.ts` via unauthenticated `fetch()`.
   - `transit.py` (`POST /railway/sync`, `POST /intercity/sync`) — Admin/sync mutation endpoints lack `require_admin`.
   - `flight_gds.py` (`GET /pnr/{pnr_code}`) — PNR retrieval endpoint lacks authentication/ownership check.
   - `otp.py`, `group_trips.py`, `subscriptions.py`, `discovery.py` — Registered in `router.py`; require contract & QA verification.
2. **Duplicate Model Imports (`backend/app/models/__init__.py`)**: Lines 124–139 contain duplicate imports for `FlightGdsBooking` and `RailwayStation`/`RailwayTrain`/`IntercityTransit`/`OtpVerification`/`SmsDispatchLog` from concurrent edits.
3. **Unintegrated / Partially Verified Migrations (`supabase/migrations/`)**: 6 untracked SQL migrations (`20261128_hotel_channel_manager_dynamic_pricing.sql`, `20261204_subscription_plans.sql`, `20261205_flight_gds_transit_and_telecommunications.sql`, `20261205_group_trip_escrow_wallet_and_split.sql`, `20261206_ai_travel_discovery_and_planner.sql`, `20261206_harden_channel_manager_and_telecom_rls.sql`). Note: `20261206_harden_channel_manager_and_telecom_rls.sql` covers 6 channel manager tables but omits `hotel_ota_connections` (which holds OTA credentials/tokens).
4. **Overlapping Cross-Agent Modifications**:
   - `packages/api-client/src/types.ts` & `client.ts` (Copilot) vs `apps/web-hotel/src/services/pmsService.ts` (Kilo Code) vs `backend/app/api/v1/endpoints/channel_manager.py` & `admin_payouts.py` (Cline).
   - `apps/web-hotel/src/context/HotelAuthContext.tsx` & `apps/web-admin/src/context/AuthContext.tsx` (uncommitted `authClient.ts` Supabase REST stubs expecting `is_active_admin` and `full_name` fields not serialized by `backend/app/schemas/user.py:CurrentUser`).
   - `apps/web-agency/src/context/AgencyContext.tsx` still retains `DEMO_TENANTS` and `usr-1` while `AgencyLayout.tsx` is locked.
   - `packages/design-system/src/Modal.tsx` and `docs/web/PHASE_6_SECURITY_VERIFICATION.md` modified alongside web portal and public web work.

### Preservation Rules
- All 146 dirty/untracked files are preserved intact.
- No destructive git operations (`reset --hard`, `clean`, force-push, blind stash/restore) are permitted.
- Concurrent writes across overlapping scopes are frozen; Phase 0 remediation executes strictly in dependency order: **Cline (Backend Security & Contracts) -> Copilot (API Client & Web Public) -> Kilo Code (Portals & PMS Integration) -> Blackbox (Independent QA & Verification)**.

---

## 2. Recent Commit Context (`git log -n 10 --oneline`)

| Commit | Summary |
|---|---|
| `eddf874` | `feat(web): complete zero-trust auth, accessible design system, and rider flow fixes` |
| `c874a38` | `docs: add phase 5 remediation report` |
| `9fa8ece` | `docs: finalize security remediation tracker and enterprise execution roadmap` |
| `1830dfd` | `docs: add enterprise disaster recovery plan` |
| `a017d10` | `docs: add observability & SRE operational strategy` |
| `5a163be` | `docs: add enterprise target architecture guide` |
| `4b45853` | `docs: add agent ownership matrix and security remediation tracker` |
| `2dce528` | `feat: complete agency customer & operations screens, rider service, and test coverage` |
| `7865d8b` | `fix(web): resolve monorepo path aliases and showToast hoisting in web apps` |
| `8b0f5ae` | `feat(integration): consolidate shared packages, agency light theme, tenant concurrency tests, and docs` |

---

## 3. Complete Working Tree File Inventory (146 Files)

### 3.1 Backend, Database & Migrations (`Cline` Exclusive Scope — 48 files)

| File Path | Owner | Status | Related Feature | Dependencies | Conflict Risk | Required Action |
|---|---|---|---|---|---|---|
| `backend/app/api/v1/endpoints/bookings.py` | Cline | Modified | Bookings & Quote Redemption | `schemas/booking.py`, `booking_service.py`, `deps.py` | **High** (Phase 0 quote contract) | Preserve; implement server-side quote generation & redemption contract |
| `backend/app/api/v1/endpoints/hotel_pms.py` | Cline | Modified | Hotel PMS Endpoints | `hotel_pms_service.py`, `schemas/hotel_pms.py` | Low | Preserve & verify with `test_hotel_pms_api.py` |
| `backend/app/api/v1/router.py` | Cline | Modified | API v1 Router Registry | All endpoint routers | **High** (7 new routers wired) | Preserve; verify all mounted routers enforce auth/RBAC |
| `backend/app/core/config.py` | Cline | Modified | App Settings & Secrets | `.env*`, `security.py` | **High** (P0 Secret Hygiene) | Remove hardcoded `TICKET_SIGNING_PRIVATE_KEY` fallback; harden `insecure_secrets` |
| `backend/app/models/__init__.py` | Cline | Modified | SQLAlchemy Model Registry | All ORM models | **Medium** (duplicate imports L124-139) | Preserve & deduplicate `FlightGdsBooking` / `transit` imports |
| `backend/app/models/ai.py` | Cline | Modified | AI Trip Planner Models | `discovery.py`, `20261206_ai_travel_discovery_and_planner.sql` | Low | Preserve & align with discovery endpoints |
| `backend/app/notifications/delivery/push.py` | Cline | Modified | FCM Push Delivery | `otp.py`, `config.py` | Low | Preserve & verify no secret leakage in logs |
| `backend/app/notifications/delivery/sms.py` | Cline | Modified | GP/Banglalink SMS Delivery | `otp.py`, `config.py` | Low | Preserve & verify error handling |
| `backend/app/schemas/hotel_pms.py` | Cline | Modified | Hotel PMS DTOs | `hotel_pms.py`, `packages/api-client` | Low | Preserve & sync OpenAPI |
| `backend/app/services/hotel_pms_service.py` | Cline | Modified | Hotel PMS Business Logic | `hotel_pms.py`, `HotelStaff` | Low | Preserve; reuse `verify_hotel_staff_access` pattern |
| `backend/app/services/ride_service.py` | Cline | Modified | Ride/Delivery Service | `rides.py` | Low | Preserve & run regression tests |
| `backend/app/websockets/connection_manager.py` | Cline | Modified | WebSocket Connection Mgr | `websockets/routes.py` | Low | Preserve & verify auth on WS routes |
| `backend/app/websockets/routes.py` | Cline | Modified | WebSocket Routes | `connection_manager.py`, `security.py` | Low | Preserve & verify JWT validation |
| `backend/tests/test_hotel_pms_api.py` | Cline | Modified | Hotel PMS API Tests | `hotel_pms.py` | Low | Preserve & run in pytest |
| `backend/app/api/v1/endpoints/channel_manager.py` | Cline | Untracked | Channel Manager & AI Pricing (22 routes) | `channel_manager_service.py`, `ai_dynamic_pricing_service.py`, `deps.py` | **CRITICAL (P0)** | Secure all 22 routes with `get_current_user` + hotel/tenant ownership validation |
| `backend/app/api/v1/endpoints/discovery.py` | Cline | Untracked | AI Discovery & Planner | `discovery_service.py`, `models/discovery.py` | Medium | Preserve; verify auth on user-scoped planner/wishlist routes |
| `backend/app/api/v1/endpoints/flight_gds.py` | Cline | Untracked | Flight GDS & PNR | `flight_gds_service.py`, `models/flight_gds.py` | **Medium** | Preserve; verify PNR lookup authorization in Phase 0/1 QA |
| `backend/app/api/v1/endpoints/group_trips.py` | Cline | Untracked | Group Trip Escrow & Split | `group_trip_escrow_service.py`, `models/group_trip.py` | Low | Preserve & verify tests |
| `backend/app/api/v1/endpoints/otp.py` | Cline | Untracked | SMS/Push OTP Flow | `sms.py`, `push.py`, `models/transit.py` | Medium | Preserve; verify `demo_otp` is never leaked in production |
| `backend/app/api/v1/endpoints/subscriptions.py` | Cline | Untracked | SaaS Subscription Plan Engine | `subscription_plan_service.py`, `models/subscription_plan.py` | Low | Preserve & verify `test_subscription_plan_api.py` |
| `backend/app/api/v1/endpoints/transit.py` | Cline | Untracked | Railway & Intercity Transit | `transit_service.py`, `models/transit.py` | **Medium** | Preserve; flag `/sync` endpoints for `require_admin` |
| `backend/app/models/discovery.py` | Cline | Untracked | Discovery ORM Models | `20261206_ai_travel_discovery_and_planner.sql` | Low | Preserve |
| `backend/app/models/flight_gds.py` | Cline | Untracked | Flight GDS ORM Model | `20261205_flight_gds_transit_and_telecommunications.sql` | Low | Preserve |
| `backend/app/models/group_trip.py` | Cline | Untracked | Group Trip Escrow Models | `20261205_group_trip_escrow_wallet_and_split.sql` | Low | Preserve |
| `backend/app/models/hotel_channel_manager.py` | Cline | Untracked | Channel Manager ORM Models | `20261128_hotel_channel_manager_dynamic_pricing.sql` | Medium | Preserve; ensure OTA credential fields are never exposed in responses |
| `backend/app/models/subscription_plan.py` | Cline | Untracked | Subscription Plan Models | `20261204_subscription_plans.sql` | Low | Preserve |
| `backend/app/models/transit.py` | Cline | Untracked | Transit & OTP Models | `20261205_flight_gds_transit_and_telecommunications.sql` | Low | Preserve |
| `backend/app/schemas/discovery.py` | Cline | Untracked | Discovery DTOs | `discovery.py`, `packages/api-client` | Low | Preserve |
| `backend/app/schemas/flight_gds.py` | Cline | Untracked | Flight GDS DTOs | `flight_gds.py` | Low | Preserve |
| `backend/app/schemas/group_trip.py` | Cline | Untracked | Group Trip DTOs | `group_trips.py` | Low | Preserve |
| `backend/app/schemas/hotel_channel_manager.py` | Cline | Untracked | Channel Manager DTOs | `channel_manager.py`, `packages/api-client` | **High** | Preserve; audit `OtaConnectionResponse` so API keys/secrets are masked |
| `backend/app/schemas/otp.py` | Cline | Untracked | OTP DTOs | `otp.py` | Low | Preserve |
| `backend/app/schemas/subscription.py` | Cline | Untracked | Subscription DTOs | `subscriptions.py` | Low | Preserve |
| `backend/app/schemas/transit.py` | Cline | Untracked | Transit DTOs | `transit.py` | Low | Preserve |
| `backend/app/services/ai_dynamic_pricing_service.py` | Cline | Untracked | AI Dynamic Pricing Service | `hotel_channel_manager.py`, `channel_manager.py` | **High** | Enforce hotel ownership & verify rule ownership before toggle/apply |
| `backend/app/services/channel_manager_service.py` | Cline | Untracked | Channel Manager Service | `hotel_channel_manager.py`, `channel_manager.py` | **High** | Enforce hotel ownership inside service methods; mask OTA secrets |
| `backend/app/services/discovery_service.py` | Cline | Untracked | Discovery Service | `discovery.py` | Low | Preserve |
| `backend/app/services/flight_gds_service.py` | Cline | Untracked | Flight GDS Service | `flight_gds.py` | Low | Preserve |
| `backend/app/services/group_trip_escrow_service.py` | Cline | Untracked | Group Trip Escrow Service | `group_trips.py` | Low | Preserve |
| `backend/app/services/subscription_plan_service.py` | Cline | Untracked | Subscription Plan Service | `subscriptions.py` | Low | Preserve |
| `backend/app/services/transit_service.py` | Cline | Untracked | Transit Service | `transit.py` | Low | Preserve |
| `backend/tests/test_channel_manager_and_pricing.py` | Cline | Untracked | Channel Manager Integration Tests | `channel_manager.py` | **High** | Expand with 401/403/cross-hotel/valid-member/invalid-hotel regression tests |
| `backend/tests/test_gds_transit_telecom.py` | Cline | Untracked | GDS/Transit/OTP Tests | `flight_gds.py`, `transit.py`, `otp.py` | Low | Preserve & run |
| `backend/tests/test_group_trip_escrow.py` | Cline | Untracked | Group Trip Escrow Tests | `group_trips.py` | Low | Preserve & run |
| `backend/tests/test_subscription_plan_api.py` | Cline | Untracked | Subscription API Tests | `subscriptions.py` | Low | Preserve & run |
| `backend/tests/test_subscription_plan_service.py` | Cline | Untracked | Subscription Service Tests | `subscription_plan_service.py` | Low | Preserve & run |
| `backend/tests/unit/test_channel_manager_dynamic_pricing.py` | Cline | Untracked | Channel Manager Unit Tests | `channel_manager_service.py`, `ai_dynamic_pricing_service.py` | Low | Preserve & run |
| `supabase/migrations/20261128_hotel_channel_manager_dynamic_pricing.sql` | Cline | Untracked | Channel Manager & Pricing Schema | `models/hotel_channel_manager.py` | Medium | Preserve; unapplied migration |
| `supabase/migrations/20261204_subscription_plans.sql` | Cline | Untracked | SaaS Subscription Schema | `models/subscription_plan.py` | Low | Preserve; unapplied migration |
| `supabase/migrations/20261205_flight_gds_transit_and_telecommunications.sql` | Cline | Untracked | GDS/Transit/OTP Schema | `models/flight_gds.py`, `models/transit.py` | Low | Preserve; unapplied migration |
| `supabase/migrations/20261205_group_trip_escrow_wallet_and_split.sql` | Cline | Untracked | Group Trip Escrow Schema | `models/group_trip.py` | Low | Preserve; unapplied migration |
| `supabase/migrations/20261206_ai_travel_discovery_and_planner.sql` | Cline | Untracked | Discovery & Planner Schema | `models/discovery.py` | Low | Preserve; unapplied migration |
| `supabase/migrations/20261206_harden_channel_manager_and_telecom_rls.sql` | Cline | Untracked | Channel Manager & OTP RLS | `20261128_*`, `20261205_*` | Medium | Preserve; verify `hotel_ota_connections` RLS coverage |

*(Note: Total backend + migration files above = 53 entries: 14 modified + 39 untracked.)*

---

### 3.2 B2B/Admin Portals & Design System (`Kilo Code` Exclusive Scope — 14 files)

| File Path | Owner | Status | Related Feature | Dependencies | Conflict Risk | Required Action |
|---|---|---|---|---|---|---|
| `apps/web-admin/src/components/auth/AdminLoginView.tsx` | Kilo Code | Modified | Admin Portal Auth | `apps/web-admin/src/context/AuthContext.tsx`, `lib/authClient.ts` | **High** | Preserve; wire consistent Supabase + `/api/v1/auth/me` bootstrap |
| `apps/web-agency/src/components/layout/AgencyLayout.tsx` | Kilo Code | Modified | Agency Portal Layout | `AgencyContext.tsx`, `services/agencyApi.ts` | **High** | Preserve; replace locked wall with verified Supabase + `/auth/me` session |
| `apps/web-hotel/src/App.tsx` | Kilo Code | Modified | Hotel Portal Shell | `HotelAuthContext.tsx`, `ChannelManagerDashboard.tsx` | Medium | Preserve; verify protected PMS routes |
| `apps/web-hotel/src/components/auth/HotelLoginView.tsx` | Kilo Code | Modified | Hotel Portal Auth | `HotelAuthContext.tsx`, `lib/authClient.ts` | **High** | Preserve; integrate Supabase Auth + `/auth/me` |
| `apps/web-hotel/src/components/layout/Sidebar.tsx` | Kilo Code | Modified | Hotel Portal Nav | `App.tsx`, `HotelAuthContext.tsx` | Low | Preserve |
| `apps/web-hotel/src/context/HotelAuthContext.tsx` | Kilo Code | Modified | Hotel Auth Context | `lib/authClient.ts`, `/api/v1/auth/me` | **High** | Preserve; align with `CurrentUser` schema, Supabase session & expiration |
| `apps/web-hotel/src/services/mockData.ts` | Kilo Code | Modified | Hotel PMS Mock Fixtures | `pmsService.ts` | Medium | Preserve; isolate from claiming live production success |
| `apps/web-hotel/src/services/pmsService.ts` | Kilo Code | Modified | Hotel PMS & Channel Manager Service | `@shopnojatra/api-client`, `channel_manager.py` | **CRITICAL (P1)** | Remove raw unauthenticated `fetch()` calls; use typed API client + auth session |
| `apps/web-hotel/src/types/pms.ts` | Kilo Code | Modified | Hotel PMS TS Types | `pmsService.ts` | Low | Preserve |
| `packages/design-system/src/Modal.tsx` | Kilo Code | Modified | Accessible Shared Modal | `web-public`, `web-agency`, `web-hotel`, `web-admin` | **Medium** (cross-app) | Preserve & verify builds across all 4 web apps |
| `apps/web-hotel/src/components/channel/ChannelManagerDashboard.tsx` | Kilo Code | Untracked | Channel Manager UI | `pmsService.ts`, `types/channelManager.ts` | **High** | Preserve; handle 401/403 and honest unavailable states |
| `apps/web-hotel/src/components/rates/AiDynamicPricingSuite.tsx` | Kilo Code | Untracked | AI Dynamic Pricing UI | `pmsService.ts`, `types/channelManager.ts` | **High** | Preserve; remove fake mutation success when API unavailable |
| `apps/web-hotel/src/lib/authClient.ts` | Kilo Code | Untracked | Hotel Supabase Auth Client | `@shopnojatra/api-client`, `/api/v1/auth/me` | **High** | Align with `@supabase/supabase-js` & standardized `CurrentUser` schema |
| `apps/web-hotel/src/types/channelManager.ts` | Kilo Code | Untracked | Channel Manager UI Types | `ChannelManagerDashboard.tsx`, `AiDynamicPricingSuite.tsx` | Low | Preserve |

---

### 3.3 Public Web, API Client, Validation & Monorepo Lockfile (`Copilot` Exclusive Scope — 43 files)

| File Path | Owner | Status | Related Feature | Dependencies | Conflict Risk | Required Action |
|---|---|---|---|---|---|---|
| `packages/api-client/src/client.ts` | Copilot | Modified | Typed SDK Client | `docs/openapi.json`, `backend/app/api/v1/` | **CRITICAL (P1)** | Fix `admin.getPayoutBatches` (`PaginatedResponse`), add typed `channelManager` & `bookings.createQuote` methods |
| `packages/api-client/src/types.ts` | Copilot | Modified | Typed SDK DTOs | `backend/app/schemas/` | **High** | Align response types with backend Pydantic schemas |
| `packages/validation/src/index.ts` | Copilot | Modified | Zod Validation Index | `discovery.ts` | Low | Preserve & typecheck |
| `packages/validation/src/discovery.ts` | Copilot | Untracked | Discovery Zod Schemas | `apps/web-public`, `discovery.py` | Low | Preserve & typecheck |
| `pnpm-lock.yaml` | Copilot / Shared | Modified | Monorepo Lockfile | `package.json` across workspace | **Medium** | Preserve; verify `pnpm install --frozen-lockfile` or workspace integrity |
| `apps/web-public/e2e/public-web.spec.ts` | Copilot | Modified | Public Web Playwright E2E | `apps/web-public` | Low | Preserve & verify |
| `apps/web-public/src/app/account/bookings/page.tsx` | Copilot | Modified | My Bookings Page | `lib/api.ts` | Low | Preserve |
| `apps/web-public/src/app/destinations/[slug]/page.tsx` | Copilot | Modified | Destination Detail Page | `lib/api.ts`, `DiscoveryActions.tsx` | Low | Preserve |
| `apps/web-public/src/app/destinations/page.tsx` | Copilot | Modified | Destinations Catalog | `DestinationDiscovery.tsx` | Low | Preserve |
| `apps/web-public/src/app/error.tsx` | Copilot | Modified | App Error Boundary | `apps/web-public` | Low | Preserve |
| `apps/web-public/src/app/flights/page.tsx` | Copilot | Modified | Flights Search Page | `FlightCard.tsx`, `lib/api.ts` | Low | Preserve |
| `apps/web-public/src/app/globals.css` | Copilot | Modified | Public Web Styles | `apps/web-public` | Low | Preserve |
| `apps/web-public/src/app/hotels/[id]/layout.tsx` | Copilot | Modified | Hotel Detail Layout | `hotels/[id]/page.tsx` | Low | Preserve |
| `apps/web-public/src/app/hotels/[id]/page.tsx` | Copilot | Modified | Hotel Detail Page | `BookingModal.tsx`, `lib/api.ts` | Low | Preserve |
| `apps/web-public/src/app/hotels/page.tsx` | Copilot | Modified | Hotels Search Page | `HotelCard.tsx`, `lib/api.ts` | Low | Preserve |
| `apps/web-public/src/app/layout.tsx` | Copilot | Modified | Root Layout | `Navbar.tsx` | Low | Preserve |
| `apps/web-public/src/app/page.tsx` | Copilot | Modified | Public Home Page | `HeroSearch.tsx`, `lib/api.ts` | Low | Preserve |
| `apps/web-public/src/app/search/page.tsx` | Copilot | Modified | Unified Search Page | `lib/api.ts`, `lib/discovery.ts` | Low | Preserve |
| `apps/web-public/src/app/sitemap.ts` | Copilot | Modified | SEO Sitemap | `lib/api.ts` | Low | Preserve |
| `apps/web-public/src/app/tours/[slug]/layout.tsx` | Copilot | Modified | Tour Detail Layout | `tours/[slug]/page.tsx` | Low | Preserve |
| `apps/web-public/src/app/tours/[slug]/page.tsx` | Copilot | Modified | Tour Detail Page | `BookingModal.tsx`, `lib/api.ts` | Low | Preserve |
| `apps/web-public/src/app/tours/page.tsx` | Copilot | Modified | Tours Search Page | `TourDiscovery.tsx` | Low | Preserve |
| `apps/web-public/src/components/BookingModal.tsx` | Copilot | Modified | Public Booking Checkout UI | `lib/api.ts`, `bookings.py` | **High** (P1 Quote Contract) | Preserve; wire to quote contract only after verified, or keep checkout disabled |
| `apps/web-public/src/components/DestinationCard.tsx` | Copilot | Modified | Destination Card | `types/index.ts` | Low | Preserve |
| `apps/web-public/src/components/FlightCard.tsx` | Copilot | Modified | Flight Card | `types/index.ts` | Low | Preserve |
| `apps/web-public/src/components/HeroSearch.tsx` | Copilot | Modified | Home Hero Search | `lib/discovery.ts` | Low | Preserve |
| `apps/web-public/src/components/HotelCard.tsx` | Copilot | Modified | Hotel Card | `types/index.ts` | Low | Preserve |
| `apps/web-public/src/components/Navbar.tsx` | Copilot | Modified | Public Navbar | `wishlist`, `compare`, `planner` | Low | Preserve |
| `apps/web-public/src/components/TourCard.tsx` | Copilot | Modified | Tour Card | `types/index.ts` | Low | Preserve |
| `apps/web-public/src/lib/api.ts` | Copilot | Modified | Public Web API Wrapper | `@shopnojatra/api-client` | **High** | Remove unnecessary raw API calls; integrate quote flow when verified |
| `apps/web-public/src/types/index.ts` | Copilot | Modified | Public Web Types | `apps/web-public` | Low | Preserve |
| `apps/web-public/tsconfig.tsbuildinfo` | Copilot | Modified | TS Incremental Cache | `apps/web-public` | Low | Preserve (build artifact) |
| `apps/web-public/src/app/compare/page.tsx` | Copilot | Untracked | Trip Compare Page | `lib/discovery.ts` | Low | Preserve |
| `apps/web-public/src/app/planner/page.tsx` | Copilot | Untracked | AI Trip Planner Page | `TripPlannerClient.tsx` | Low | Preserve |
| `apps/web-public/src/app/planner/shared/[token]/page.tsx` | Copilot | Untracked | Shared Trip Plan Page | `lib/api.ts` | Low | Preserve |
| `apps/web-public/src/app/wishlist/page.tsx` | Copilot | Untracked | Wishlist Page | `SavedItemsPage.tsx` | Low | Preserve |
| `apps/web-public/src/components/BudgetEstimator.tsx` | Copilot | Untracked | Budget Estimator UI | `discovery.py` | Low | Preserve |
| `apps/web-public/src/components/DestinationDiscovery.tsx` | Copilot | Untracked | Destination Discovery UI | `lib/api.ts` | Low | Preserve |
| `apps/web-public/src/components/DiscoveryActions.tsx` | Copilot | Untracked | Save/Compare Actions | `lib/discovery.ts` | Low | Preserve |
| `apps/web-public/src/components/SavedItemsPage.tsx` | Copilot | Untracked | Saved Items View | `lib/discovery.ts` | Low | Preserve |
| `apps/web-public/src/components/TourDiscovery.tsx` | Copilot | Untracked | Tour Discovery UI | `lib/api.ts` | Low | Preserve |
| `apps/web-public/src/components/TripPlannerClient.tsx` | Copilot | Untracked | AI Trip Planner Client | `packages/api-client` | Low | Preserve |
| `apps/web-public/src/lib/discovery.test.ts` | Copilot | Untracked | Discovery Unit Tests | `lib/discovery.ts` | Low | Preserve & run |
| `apps/web-public/src/lib/discovery.ts` | Copilot | Untracked | Discovery Helper Lib | `@shopnojatra/api-client` | Low | Preserve |

*(Note: 44 entries in Copilot/shared workspace scope including `pnpm-lock.yaml`.)*

---

### 3.4 Architecture & Engineering Documentation (`Antigravity` / `Cline` / `Kilo Code` — 18 files)

| File Path | Owner | Status | Related Feature | Dependencies | Conflict Risk | Required Action |
|---|---|---|---|---|---|---|
| `docs/web/PHASE_6_SECURITY_VERIFICATION.md` | Kilo Code / Blackbox | Modified | Web Security Audit | `apps/web-*` | **Medium** | Preserve |
| `docs/architecture/AGENT_OWNERSHIP_MATRIX.md` | Antigravity | Untracked | Multi-Agent Governance | All subsystems | Low | Preserve |
| `docs/architecture/API_CONTRACT_GOVERNANCE.md` | Antigravity | Untracked | OpenAPI & DTO Governance | `packages/api-client`, `backend/` | Low | Preserve |
| `docs/architecture/CTO_EXECUTIVE_REPORT.md` | Antigravity | Untracked | CTO Baseline Audit | All gates | Low | Preserve |
| `docs/architecture/ENGINEERING_ROADMAP.md` | Antigravity | Untracked | Dependency Roadmap | Phase 0-5 | Low | Preserve |
| `docs/architecture/MASTER_SYSTEM_MAP.md` | Antigravity | Untracked | System Architecture Map | All subsystems | Low | Preserve |
| `docs/architecture/PRODUCTION_READINESS_SCORECARD.md` | Antigravity | Untracked | Release Scorecard | Gate A-E | Low | Preserve |
| `docs/backend/SAAS_MONETIZATION_GAP_ANALYSIS.md` | Cline | Untracked | SaaS Gap Analysis | `subscriptions.py` | Low | Preserve |
| `docs/backend/SAAS_SUBSCRIPTION_PLAN_ENGINE_REPORT.md` | Cline | Untracked | Subscription Engine Report | `subscriptions.py` | Low | Preserve |
| `docs/web/PHASE_7_REMAINING_BLOCKERS.md` | Kilo Code / Copilot | Untracked | Web Blockers Report | `apps/web-*` | Low | Preserve |
| `docs/web/PHASE_7_RESPONSIVE_ACCESSIBILITY_REPORT.md` | Kilo Code / Copilot | Untracked | A11y & Responsive Report | `apps/web-*`, `design-system` | Low | Preserve |
| `docs/web/PHASE_7_VERIFICATION_REPORT.md` | Blackbox / Kilo Code | Untracked | Web Verification | `apps/web-*` | Low | Preserve |
| `docs/web/PHASE_7_WEB_UX_IMPLEMENTATION_REPORT.md` | Kilo Code / Copilot | Untracked | Web UX Report | `apps/web-*` | Low | Preserve |
| `docs/web/PHASE_9_API_DEPENDENCIES.md` | Kilo Code | Untracked | Hotel PMS API Deps | `apps/web-hotel`, `channel_manager.py` | Low | Preserve |
| `docs/web/PHASE_9_FRONT_DESK_REPORT.md` | Kilo Code | Untracked | Front Desk PMS Report | `apps/web-hotel` | Low | Preserve |
| `docs/web/PHASE_9_HOTEL_PMS_IMPLEMENTATION_REPORT.md` | Kilo Code | Untracked | Hotel PMS Report | `apps/web-hotel` | Low | Preserve |
| `docs/web/PHASE_9_HOUSEKEEPING_REPORT.md` | Kilo Code | Untracked | Housekeeping PMS Report | `apps/web-hotel` | Low | Preserve |
| `docs/web/PHASE_9_VERIFICATION_REPORT.md` | Blackbox / Kilo Code | Untracked | Hotel PMS Verification | `apps/web-hotel` | Low | Preserve |

---

### 3.5 Preserved Mobile App (`src/` Scope — 13 files, Read-Only During Phase 0)

| File Path | Owner | Status | Related Feature | Dependencies | Conflict Risk | Required Action |
|---|---|---|---|---|---|---|
| `src/screens/BusLiveTrackingScreen.tsx` | Preserved Mobile | Modified | Bus Live Tracking | `transitTelemetryService.ts` | Low | Preserve untouched during Phase 0 |
| `src/screens/FlightsScreen.tsx` | Preserved Mobile | Modified | Mobile Flight GDS UI | `flightGdsService.ts` | Low | Preserve untouched during Phase 0 |
| `src/screens/GroupTripScreen.tsx` | Preserved Mobile | Modified | Group Trip Escrow UI | `groupTripService.ts`, `GroupTripWalletHub.tsx` | Low | Preserve untouched during Phase 0 |
| `src/screens/TrainLiveTrackingScreen.tsx` | Preserved Mobile | Modified | Train Live Tracking | `transitTelemetryService.ts` | Low | Preserve untouched during Phase 0 |
| `src/screens/TrainsScreen.tsx` | Preserved Mobile | Modified | Mobile Trains UI | `transitTelemetryService.ts` | Low | Preserve untouched during Phase 0 |
| `src/services/auth.ts` | Preserved Mobile | Modified | Mobile Auth Service | Supabase Mobile Auth | Low | Preserve untouched during Phase 0 |
| `src/services/trip/groupTripService.ts` | Preserved Mobile | Modified | Group Trip Service | `group_trips.py` | Low | Preserve untouched during Phase 0 |
| `src/components/trip/GroupTripDepositModal.tsx` | Preserved Mobile | Untracked | Escrow Deposit Modal | `GroupTripScreen.tsx` | Low | Preserve untouched during Phase 0 |
| `src/components/trip/GroupTripWalletHub.tsx` | Preserved Mobile | Untracked | Escrow Wallet Hub | `groupWalletService.ts` | Low | Preserve untouched during Phase 0 |
| `src/services/flightGdsService.ts` | Preserved Mobile | Untracked | Mobile Flight GDS Client | `flight_gds.py` | Low | Preserve untouched during Phase 0 |
| `src/services/transitTelemetryService.ts` | Preserved Mobile | Untracked | Mobile Transit Telemetry | `transit.py` | Low | Preserve untouched during Phase 0 |
| `src/services/trip/__tests__/groupWalletService.test.ts` | Preserved Mobile | Untracked | Group Wallet Unit Tests | `groupWalletService.ts` | Low | Preserve untouched during Phase 0 |
| `src/services/trip/groupWalletService.ts` | Preserved Mobile | Untracked | Group Wallet Service | `group_trips.py` | Low | Preserve untouched during Phase 0 |

---

## 4. Phase 0 Sequential Execution Order (Dependency-Safe Isolation)

Because all 146 uncommitted entries sit in a single shared working tree on `integration/approved-baseline`, concurrent multi-agent edits in the same tree are halted until Phase 0 completes:

1. **Stage 1 — Cline (Backend Security & Contracts)**:
   - Deduplicate `backend/app/models/__init__.py` (preserve all imports).
   - Secure all 22 routes in `backend/app/api/v1/endpoints/channel_manager.py` + service-layer ownership checks + OTA credential masking + regression tests.
   - Remediate `backend/app/core/config.py` secret fallbacks + audit root `.env*` with Antigravity.
   - Harden `backend/app/core/security.py` `decode_supabase_jwt` RS256 fail-closed + issuer/audience/kid validation + unit tests.
   - Standardize `/api/v1/auth/me` contract (`CurrentUser` / tenant memberships) for portals.
   - Design & implement server-side `booking_quotes` quote-generation & atomic redemption contract in `bookings.py` / `booking_service.py` / `payments.py`.
2. **Stage 2 — Copilot (`packages/api-client`, `packages/validation`, `apps/web-public`)**:
   - Fix `admin.getPayoutBatches` (`PaginatedResponse<PayoutBatchResponse>`) and inspect all SDK/backend contract mismatches.
   - Add typed `channelManager` and `bookings` quote/redemption methods to `@shopnojatra/api-client`.
   - Remove unnecessary raw API calls in `apps/web-public` and integrate quote checkout only after backend tests pass (keeping checkout safely gated until verified).
3. **Stage 3 — Kilo Code (`apps/web-agency`, `apps/web-hotel`, `apps/web-admin`)**:
   - Implement shared Supabase Auth + `GET /api/v1/auth/me` bootstrap across all 3 portals (no `DEMO_TENANTS`, no `usr-1`, no local role switching).
   - Refactor `apps/web-hotel/src/services/pmsService.ts` to eliminate raw unauthenticated `fetch()` calls, use `@shopnojatra/api-client`, handle 401/403, and remove fake successful mutations.
4. **Stage 4 — Blackbox (Independent Verification)**:
   - Independently execute and verify backend pytest suites, frontend unit/typecheck/build checks, and report exact counts without extrapolation.
