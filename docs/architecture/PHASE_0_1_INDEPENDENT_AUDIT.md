# SHOPNOJATRA — PHASE 0.1: Independent Security, Integration & Production Readiness Audit

**Audit Date:** 2026-12-01  
**Branch:** `integration/approved-baseline`  
**Scope:** AI-Powered Travel Discovery & Smart Trip Planner + Phase 0 Security Blockers  
**Final Decision:** **NO-GO** (for production release; remediation required on Supabase RLS, secret hygiene, and checkout quote-redemption before production launch)

---

## 1. Executive Summary

An independent code, schema, contract, and test audit was performed across the newly implemented **AI-Powered Travel Discovery & Smart Trip Planner** feature and the previously flagged **Phase 0 security blockers**.

**What is genuinely working:**
- All **322 backend tests** pass (`0` failures, `0` skips), including **7** discovery/planner tests and **44** targeted security/discovery/booking/webhook tests.
- All **7** public web unit tests (`vitest`), TypeScript typecheck (`tsc --noEmit`), ESLint (`0` errors, `4` warnings), and `next build` (20 routes) pass.
- Previous Phase 0 blockers on **RS256 fail-closed JWT verification** (`decode_supabase_jwt`), **Channel Manager hotel ownership enforcement** (`verify_hotel_channel_access`), **Portal Supabase + `/api/v1/auth/me` wiring** (Admin & Hotel portals), and **Public Checkout Safety Gate** (`submitBooking` throwing HTTP 501) are verified in place.

**Why the verdict is NO-GO for production:**
1. **P0 — Missing Supabase RLS Policies on New Discovery Tables** (`supabase/migrations/20261206_ai_travel_discovery_and_planner.sql`): `destinations`, `discovery_wishlist_items`, and `discovery_search_history` are created without `ENABLE ROW LEVEL SECURITY` or RLS policies, exposing user-owned rows if accessed via Supabase PostgREST with the anon/authenticated key.
2. **P0 — Backend `DATABASE_URL` Variable Present in Root `.env.local`**: Root `.env.local` (primarily holding `EXPO_PUBLIC_*` client config) contains `DATABASE_URL`, creating credential-leakage risk if copied or misconfigured in client build contexts.
3. **P0 — Checkout Quote-Redemption Contract Incomplete** (`backend/app/schemas/booking.py`, `backend/app/api/v1/endpoints/bookings.py`): `BookingItemCreate` still accepts caller-supplied `unit_price: float`, and `POST /api/v1/bookings` does not yet redeem a server-signed quote token. Public checkout remains safely disabled (`501`) in `apps/web-public/src/lib/api.ts`, which blocks end-to-end booking completion.

---

## 2. Actual Files Inspected

- **Backend Discovery & AI:**
  - `backend/app/api/v1/endpoints/discovery.py`
  - `backend/app/services/discovery_service.py`
  - `backend/app/services/gemini_service.py`
  - `backend/app/schemas/discovery.py`
  - `backend/app/models/discovery.py`
  - `backend/app/models/ai.py`
  - `backend/tests/test_discovery_and_planner.py`
- **Backend Core, Auth, Channel Manager & Bookings:**
  - `backend/app/api/deps.py`
  - `backend/app/core/security.py`
  - `backend/app/core/config.py`
  - `backend/app/api/v1/endpoints/channel_manager.py`
  - `backend/app/services/channel_manager_service.py`
  - `backend/app/api/v1/endpoints/bookings.py`
  - `backend/app/schemas/booking.py`
- **Migrations & Env Files (names/keys only):**
  - `supabase/migrations/20261206_ai_travel_discovery_and_planner.sql`
  - `supabase/migrations/20261206_harden_channel_manager_and_telecom_rls.sql`
  - `.env.local`, `.env.example` (variable names inspected; no secret values read or logged)
- **Frontend & Shared Packages:**
  - `apps/web-public/src/lib/api.ts`, `apps/web-public/src/lib/api.test.ts`
  - `apps/web-public/src/components/DestinationDiscovery.tsx`, `TourDiscovery.tsx`, `TripPlannerClient.tsx`, `BudgetEstimator.tsx`, `DiscoveryActions.tsx`, `SavedItemsPage.tsx`, `Navbar.tsx`
  - `apps/web-public/src/app/destinations/[slug]/page.tsx`, `apps/web-public/src/app/planner/page.tsx`, `apps/web-public/src/app/planner/shared/[token]/page.tsx`, `apps/web-public/src/app/sitemap.ts`, `apps/web-public/src/app/auth/login/page.tsx`
  - `packages/api-client/src/client.ts`, `packages/api-client/src/types.ts`
  - `packages/validation/src/discovery.ts`, `packages/validation/src/index.ts`
  - `apps/web-admin/src/context/AuthContext.tsx`, `apps/web-hotel/src/context/HotelAuthContext.tsx`, `apps/web-agency/src/components/layout/AgencyLayout.tsx`

---

## 3. Verified Implementation Status

| Component | Status | Verification Evidence |
| :--- | :--- | :--- |
| Destination Discovery API & DB Model | Implemented (with RLS gap) | `Destination` model, `list_destinations`, `get_destination_by_slug`, tested in `test_discovery_and_planner.py` |
| Advanced Tour Search & Search History | Implemented | `search_tours`, `DiscoverySearchHistory`, `available_only` returns `[]` rather than faking live dates |
| AI Smart Trip Planner + Fallback | Implemented | `generate_smart_trip_plan` validates JSON against `SmartTripPlanResponse`; falls back deterministically |
| Budget Estimator (`Decimal`) | Implemented | `calculate_budget_estimate` uses `Decimal` + `ROUND_HALF_UP`, refuses invented FX rates |
| Saved Itinerary CRUD & Public Share | Implemented | Ownership enforced in `_get_owned_plan`; `PublicSharedTripPlanResponse` excludes `user_id` |
| Wishlist & Recommendations | Implemented (with UI sync gap) | Backend enforces `user_id`; `SavedItemsPage.tsx` has an empty-list sync edge case |
| Shared Zod & API Client | Partially Wired | Schemas exist in `packages/validation/src/discovery.ts` but are not imported in `TripPlannerClient.tsx` |
| Public Booking Checkout | Intentionally Disabled (Blocker) | `submitBooking` throws `501`; `BookingItemCreate` still accepts `unit_price` |

---

## 4. Security Findings Ranked P0 / P1 / P2 / P3

### [P0] Missing Row-Level Security (RLS) on New Discovery Tables
- **File & Line:** `supabase/migrations/20261206_ai_travel_discovery_and_planner.sql` (lines 1–73)
- **Evidence:** `CREATE TABLE` statements for `public.destinations`, `public.discovery_wishlist_items`, and `public.discovery_search_history` lack `ALTER TABLE ... ENABLE ROW LEVEL SECURITY;` and `CREATE POLICY ...`.
- **Impact:** Application-level ownership checks in FastAPI do not protect Supabase PostgREST/anon-key queries. Any direct Supabase client query against `discovery_wishlist_items` or `discovery_search_history` could read or mutate other users' records if RLS is disabled.
- **Recommended Correction:** Enable RLS on all three tables: public `SELECT` for active `destinations`, and `auth.uid() = user_id` scoped policies for `discovery_wishlist_items` and `discovery_search_history` (plus `service_role` full access). Also confirm `trip_plans` RLS allows `is_public = TRUE` reads only via safe RPC/API.
- **Responsible Agent:** Cline (Backend & Migrations)
- **Acceptance Criteria:** Migration enables RLS on all 3 tables with verified user-scoped policies; negative cross-user access test passes.

### [P0] `DATABASE_URL` Credential Variable Present in Root `.env.local`
- **File & Line:** `.env.local` (root workspace)
- **Evidence:** Variable name inspection showed `EXPO_PUBLIC_SUPABASE_URL`, `EXPO_PUBLIC_SUPABASE_ANON_KEY`, `EXPO_PUBLIC_SUPABASE_KEY`, and `DATABASE_URL` in root `.env.local`.
- **Impact:** Root `.env.local` is intended for Expo/client configuration; placing `DATABASE_URL` there risks accidental exposure or confusion between backend and client environments.
- **Recommended Correction:** Move `DATABASE_URL` exclusively to `backend/.env` (or secret manager) and remove it from root `.env.local`.
- **Responsible Agent:** Antigravity / DevOps
- **Acceptance Criteria:** Root `.env.local` contains only `EXPO_PUBLIC_*` variables; backend tests/server read `DATABASE_URL` solely from `backend/.env`.

### [P0] Booking Checkout Still Accepts Client-Supplied `unit_price`
- **File & Line:** `backend/app/schemas/booking.py` (`BookingItemCreate.unit_price`, line 37) and `apps/web-public/src/lib/api.ts` (`submitBooking`, lines 271–280)
- **Evidence:** `BookingItemCreate` requires `unit_price: float` from the caller; `POST /api/v1/bookings/public-quote` exists as a preview, but `POST /api/v1/bookings` does not yet redeem a server-signed quote token. `submitBooking` safely blocks checkout with `501`.
- **Impact:** Public tour/hotel/flight checkout cannot be enabled safely until server-side quote redemption is implemented.
- **Recommended Correction:** Implement signed/persisted `booking_quotes` redemption in `POST /api/v1/bookings` where the server computes and locks `unit_price`, ignoring client-supplied prices.
- **Responsible Agent:** Cline (Backend) + Codex (Frontend)
- **Acceptance Criteria:** `POST /api/v1/bookings` rejects price tampering and derives totals strictly from server-side quote/inventory records.

### [P1] Unvalidated `WishlistItemCreate.href` Allows Non-Relative URLs
- **File & Line:** `backend/app/schemas/discovery.py` (`WishlistItemCreate.href`, line 294)
- **Evidence:** `href: str = Field(..., min_length=1, max_length=300)` has no validator ensuring it starts with `/`.
- **Impact:** A crafted API payload could store `javascript:...` or external phishing URLs rendered in `<Link href={item.href}>`.
- **Recommended Correction:** Add a Pydantic `@field_validator("href")` requiring `href.startswith("/")` and rejecting `//` protocol-relative URLs.
- **Responsible Agent:** Cline
- **Acceptance Criteria:** `POST /api/v1/discovery/wishlist` returns `422` for `javascript:alert(1)` or `https://evil.example`.

### [P1] Unbounded `SavedTripPlanCreate.itinerary_data` & `SavedTripPlanUpdate.itinerary_data`
- **File & Line:** `backend/app/schemas/discovery.py` (lines 204, 219)
- **Evidence:** `itinerary_data: Dict[str, Any]` accepts arbitrary unvalidated JSON dicts of any depth/size.
- **Impact:** Authenticated users could persist oversized or malformed JSON payloads and expose them via `/planner/shared/{share_token}`.
- **Recommended Correction:** Validate `itinerary_data` against a bounded schema (or enforce max serialized byte size, e.g. 64 KB, and strict day/activity structure).
- **Responsible Agent:** Cline
- **Acceptance Criteria:** Oversized or malformed `itinerary_data` payloads return `422`.

### [P1] Authenticated Discovery Endpoints Missing Rate Limiting & Share Token Expiry
- **File & Line:** `backend/app/api/v1/endpoints/discovery.py` (lines 180–342)
- **Evidence:** Public endpoints have `@limiter.limit(...)`, whereas `list_my_trip_plans`, `save_trip_plan`, `update_my_trip_plan`, `duplicate_my_trip_plan`, `share_my_trip_plan`, `list_wishlist`, `add_wishlist_item`, and `remove_wishlist_item` have no rate-limit decorators. `share_token` supports revocation (`is_public=False`) but has no expiration timestamp.
- **Impact:** Authenticated abuse/spam of plan duplication or wishlist writes is not throttled per-endpoint.
- **Recommended Correction:** Add `@limiter.limit("30/minute")` (or `"60/minute"`) on authenticated mutation/read endpoints and consider optional `share_expires_at` support.
- **Responsible Agent:** Cline
- **Acceptance Criteria:** All endpoints in `discovery.py` have explicit rate-limit decorators.

### [P2] In-Memory Pagination & `SELECT count(*)` Seeding on Every Discovery Read
- **File & Line:** `backend/app/services/discovery_service.py` (`ensure_destinations_seeded`, `list_destinations`, `search_tours`)
- **Evidence:** `list_destinations` and `search_tours` fetch all matching rows into Python (`all_rows = (await db.execute(stmt)).scalars().all()`) before slicing `[start : start + page_size]`, and `ensure_destinations_seeded` runs a `COUNT(*)` query on every request.
- **Impact:** Safe for the current ~8–50 item catalog, but will degrade DB memory/latency as catalog size grows.
- **Recommended Correction:** Move seeding to an idempotent CLI/migration seed script and apply SQL `OFFSET`/`LIMIT` + JSONB containment filters in Postgres.
- **Responsible Agent:** Cline
- **Acceptance Criteria:** SQL queries execute `LIMIT`/`OFFSET` at the database layer.

### [P2] Zod Schemas Defined in `packages/validation` Not Wired into Planner/Budget UI
- **File & Line:** `packages/validation/src/discovery.ts`, `apps/web-public/src/components/TripPlannerClient.tsx`, `apps/web-public/src/components/BudgetEstimator.tsx`
- **Evidence:** `smartTripPlanRequestSchema` and `budgetEstimateRequestSchema` exist in `@shopnojatra/validation`, but neither `TripPlannerClient.tsx` nor `BudgetEstimator.tsx` imports them. Also `travel_style`, `accommodation_preference`, and `transportation_preference` are `z.string()` rather than enum literals.
- **Impact:** Client-side validation relies on HTML5 attributes instead of shared Zod validation, risking drift from Pydantic schemas.
- **Recommended Correction:** Import and validate form payloads with `@shopnojatra/validation` before calling `customApiClient.discovery.*`.
- **Responsible Agent:** Codex
- **Acceptance Criteria:** Invalid inputs are caught by Zod before network dispatch; enum values match Pydantic.

### [P2] Authenticated Empty Wishlist Falls Back to Local Guest Items in UI
- **File & Line:** `apps/web-public/src/components/SavedItemsPage.tsx` (lines 25–48)
- **Evidence:** `if (res.data && res.data.length > 0)` only replaces `items` when backend wishlist is non-empty; if an authenticated user has 0 backend items, stale browser `localStorage` items remain displayed.
- **Impact:** Confusing UX where an authenticated user's empty account wishlist appears to contain local guest items.
- **Recommended Correction:** When `isAuthenticated` is true, set `items` to the mapped `res.data` unconditionally (even when empty).
- **Responsible Agent:** Codex
- **Acceptance Criteria:** Authenticated users with an empty backend wishlist see the empty state.

### [P2] Client-Side `TourDiscovery` Category Filter Not Applied Without Backend Search
- **File & Line:** `apps/web-public/src/components/TourDiscovery.tsx` (lines 116–150) and `apps/web-public/src/types/index.ts`
- **Evidence:** `Tour` interface lacks `category`, so changing the Category dropdown updates URL params and `runBackendSearch()` but does not filter `initialTours` client-side.
- **Impact:** Selecting a category without clicking "Search Marketplace" does not filter the currently displayed cards.
- **Recommended Correction:** Add `category?: string` to `Tour`, map `travel_category` in `api.ts`, and include `categoryMatch` in `TourDiscovery.tsx`.
- **Responsible Agent:** Codex
- **Acceptance Criteria:** Category dropdown filters both client-side and via backend search.

### [P3] ESLint Warnings in Public Web App
- **File & Line:** `apps/web-public/src/app/destinations/page.tsx:13`, `apps/web-public/src/app/planner/shared/[token]/page.tsx:30`, `apps/web-public/src/lib/theme-context.tsx:21`
- **Evidence:** `eslint src e2e` reported 0 errors and 4 warnings (`no-empty-pattern`, `@typescript-eslint/array-type`, `no-unused-vars`).
- **Recommended Correction:** Clean up the 4 warnings.
- **Responsible Agent:** Codex

---

## 5. Backend / API Contract & Frontend Integration Findings

- **Auth Token Transmission:** `customApiClient` in `apps/web-public/src/lib/api.ts` retrieves the Supabase session access token via `createSupabaseBrowserClient()` and sends it as `Authorization: Bearer <token>`.
- **Public vs. Private Routes:** `sitemap.ts` includes only public static routes (`/`, `/search`, `/destinations`, `/hotels`, `/tours`, `/flights`, `/planner`, `/about`, `/contact`, `/privacy`, `/terms`) and destination/tour slugs; private `/account/*` and `/planner/shared/[token]` are excluded.
- **Mock Data Handling:** `getDestinations()` in `apps/web-public/src/lib/api.ts` calls `/api/v1/discovery/destinations` first and falls back to `DESTINATIONS` editorial guide metadata only when the backend API is unreachable (e.g., offline build/unit tests). `searchFlights` and `searchHotels` never fabricate inventory.

---

## 6. Database & Migration Findings

- `supabase/migrations/20261206_ai_travel_discovery_and_planner.sql` uses `CREATE TABLE IF NOT EXISTS` and `ADD COLUMN IF NOT EXISTS`, making it re-runnable and backward-compatible with existing `trip_plans` rows.
- Foreign keys: `discovery_wishlist_items` and `discovery_search_history` store `user_id UUID NOT NULL` without FK to `auth.users(id)` (consistent with several other tables in the repo, though adding `REFERENCES auth.users(id) ON DELETE CASCADE` is recommended if Supabase auth schema is targeted).
- App startup when migration is not yet applied: Endpoints do not run on app import; `ensure_destinations_seeded` only executes when a discovery endpoint is called.
- **Critical Gap:** RLS is missing in `20261206_ai_travel_discovery_and_planner.sql` (see P0 above).

---

## 7. AI Safety & Financial Correctness Findings

- **AI Safety:** `GeminiConciergeService.text_completion` reads `settings.GEMINI_API_KEY` server-side, uses `gemini_circuit_breaker`, and never exposes API keys in responses or logs. User inputs are serialized into JSON rather than raw prompt concatenation, and AI responses are strictly validated with `SmartTripPlanResponse.model_validate(...)` before returning or persisting. Invalid JSON or provider exceptions fall back deterministically to `_build_fallback_smart_plan`, with `is_estimate=True` and explicit `data_availability_notes`.
- **Financial Correctness:** `calculate_budget_estimate` uses `Decimal` with `ROUND_HALF_UP` (`TWO_PLACES = Decimal("0.01")`), keeps `estimated_breakdown` and `confirmed_breakdown` strictly separate, and sets `fx_conversion_available = False` with an honest `fx_note` when `target_currency != currency` (never inventing FX rates).

---

## 8. Regression Test Results (Exact Observed Counts)

| Check / Suite | Command | Collected | Passed | Failed | Skipped | Errors | Notes |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| Discovery & Planner Backend | `pytest tests/test_discovery_and_planner.py -v` | 7 | 7 | 0 | 0 | 0 | 11.52s |
| Existing Itinerary Saga | `pytest tests/test_itinerary_marketplace_and_saga.py -v` | 2 | 2 | 0 | 0 | 0 | 0.50s |
| Targeted Security & Booking | `pytest tests/test_discovery_and_planner.py ... test_payment_webhooks.py -q` | 44 | 44 | 0 | 0 | 0 | 48.11s |
| **Full Backend Suite** | `pytest tests/ -q --tb=no` | **322** | **322** | **0** | **0** | **0** | 508.22s (83 warnings) |
| Public Web Unit Tests | `pnpm --filter @shopnojatra/web-public test` | 7 | 7 | 0 | 0 | 0 | 2 files (`vitest`) |
| Public Web Typecheck | `pnpm --filter @shopnojatra/web-public typecheck` | — | Pass | 0 | — | 0 | `tsc --noEmit` |
| Public Web Lint | `pnpm --filter @shopnojatra/web-public lint` | — | Pass | 0 | — | 0 | 0 errors, 4 warnings |
| Public Web Build | `pnpm --filter @shopnojatra/web-public build` | — | Pass | 0 | — | 0 | 20 routes built |
| Playwright E2E (`public-web.spec.ts`) | Not run | — | — | — | — | — | Requires live backend + Next.js server |

---

## 9. Previous Phase 0 Blocker Status

| Blocker | Current Status | Verification Evidence |
| :--- | :--- | :--- |
| **P0: Channel Manager Auth & Membership** | **RESOLVED** | All 21 management routes in `channel_manager.py` require `get_current_user`; `ChannelManagerService` enforces `verify_hotel_channel_access` (`HotelStaff` / `AdminUser`), plus `20261206_harden_channel_manager_and_telecom_rls.sql`. |
| **P0: Secret Hygiene** | **PARTIALLY RESOLVED (OPEN)** | `backend/app/core/config.py` enforces strict production startup validation; however, root `.env.local` still contains `DATABASE_URL`. |
| **P0: Secure Booking** | **SAFELY MITIGATED / OPEN** | `submitBooking` in `apps/web-public/src/lib/api.ts` throws `501`; `BookingItemCreate` still accepts `unit_price` and quote redemption is not yet implemented. |
| **P1: JWT RS256 Fail-Closed** | **RESOLVED** | `decode_supabase_jwt` in `backend/app/core/security.py` fails closed when JWKS is unavailable and never falls back to HS256. |
| **P1: Portal Authentication** | **RESOLVED** | Admin (`AuthContext.tsx`), Hotel (`HotelAuthContext.tsx`), and Agency (`AgencyLayout.tsx` + `useAgency`) wire real Supabase sessions and server-side role/tenant checks. |

---

## 10. Recommended Remediation Sequence (Next Phase)

1. **Cline (Backend & Migrations):** Add RLS policies to `supabase/migrations/20261206_ai_travel_discovery_and_planner.sql`, add `WishlistItemCreate.href` validation, bound `itinerary_data` schema/size, and add `@limiter.limit` to authenticated discovery routes.
2. **Antigravity / DevOps:** Remove `DATABASE_URL` from root `.env.local` and verify `.env*` separation.
3. **Codex (Frontend):** Wire `@shopnojatra/validation` Zod schemas into `TripPlannerClient.tsx` & `BudgetEstimator.tsx`, fix empty authenticated wishlist state in `SavedItemsPage.tsx`, add `category` filtering to `TourDiscovery.tsx`, and clean up the 4 ESLint warnings.
4. **Cline + Codex (Booking Phase):** Implement server-signed quote redemption in `POST /api/v1/bookings` before enabling `submitBooking` in `apps/web-public`.
