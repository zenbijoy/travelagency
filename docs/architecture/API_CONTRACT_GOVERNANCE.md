# ShopnoJatra — API Contract Governance

**Document Owner**: Antigravity (CTO & Principal Enterprise Architect)  
**Single Source of Truth**: FastAPI Pydantic v2 schemas → `docs/openapi.json` (exported via `pnpm run export:openapi` / `backend/scripts/export_openapi.py`) → `@shopnojatra/api-client` (`packages/api-client/`) + `@shopnojatra/validation` (`packages/validation/`).

---

## 1. Governance Rules

1. **Zero Duplicate Clients**: All web apps (`web-public`, `web-agency`, `web-hotel`, `web-admin`) MUST call the backend exclusively through `@shopnojatra/api-client` (`ShopnoJatraClient`). Direct `fetch()` calls (such as those in `apps/web-hotel/src/services/pmsService.ts` lines 806–841 for `/api/v1/channel-manager/*`) are prohibited.
2. **No Mock Fallbacks in Production Services**: Service layers must surface typed `ApiClientError` states to UI error boundaries instead of silently catching network/401 errors and returning `DEMO_TENANTS` or `INITIAL_*` mock arrays.
3. **Server-Authoritative Pricing & Tenant Context**:
   - Requests must NEVER send client-authoritative `unit_price`, `total_amount`, `role`, or unverified `tenant_id`.
   - Authenticated clients must resolve Bearer JWTs dynamically from Supabase Auth (`getSession()`) and pass `X-Tenant-Id` only when disambiguating multi-tenant memberships.
4. **OpenAPI Drift Gate**: Any PR modifying `backend/app/schemas/` or `backend/app/api/v1/endpoints/` must regenerate `docs/openapi.json` and update `packages/api-client/src/types.ts` & `client.ts` in the same change sequence.

---

## 2. Application-by-Application Contract Audit

### 2.1 `apps/web-public` (Next.js 15 Public Marketplace)
- **Existing Connected Endpoints**:
  - `GET /api/v1/flights/search` (`customApiClient.flights.search`)
  - `GET /api/v1/hotels/search`, `GET /api/v1/hotels/{id}`, `GET /api/v1/hotels/{id}/rooms` (`customApiClient.hotels.*`)
  - `GET /api/v1/itineraries` (`customApiClient.request("/api/v1/itineraries")`)
- **Authentication**: Uses `createSupabaseBrowserClient().auth.getSession()` in `customApiClient.getToken`.
- **Critical Contract Gaps**:
  - **Checkout Blocked (501)**: `submitBooking()` in `apps/web-public/src/lib/api.ts` throws `501` because `POST /api/v1/bookings` (`backend/app/schemas/booking.py:37`) accepts caller-supplied `unit_price: float` instead of a server-generated, time-bounded `quote_id` (`POST /api/v1/bookings/quote` → `POST /api/v1/bookings` redemption).
  - **Static Editorial Data**: `getDestinations()` and `getDestinationBySlug()` return static `DESTINATIONS` from `mock-data.ts`.
  - **Missing Reviews & Departures**: `mapHotel()` hardcodes `reviews: []`; `mapTour()` hardcodes `departureDates: []`.
  - **Loading / Error States**: `error.tsx` and unavailable-state banners exist; live retry/pagination for search results not yet wired.

### 2.2 `apps/web-agency` (React/Vite Agency Portal)
- **Portal State**: Locked behind `AgencyLayout.tsx` ("Portal access paused").
- **Existing Client Wiring**: `agencyApi.ts` initializes `agencyApiClient` and defines `fetchLiveAgencyEarningsSummary()` (`/api/v1/agency/earnings/summary`) and `fetchLiveAgencyBookings()` (`/api/v1/bookings`).
- **Contract & Auth Gaps**:
  - **Auth**: `agencyApiClient.getToken` reads `localStorage` (`shopnojatra_access_token` / `sj_agency_token`) instead of Supabase session; `AgencyContext.tsx` does not call `GET /api/v1/auth/me` and still initializes `DEMO_TENANTS[0]` + hardcoded `usr-1` + `AGENCY_OWNER`.
  - **Mock Fallbacks**: `fetchLiveAgencyBookings()` silently falls back to `getTenantBookings('agency-green-holidays')` (600+ generated mock rows) on error.
  - **Missing Backend Endpoints**: Agency dashboard KPIs, agency customer CRM CRUD, agency package/tour builder, agency team member invite/RBAC management, and agency-initiated payout requests.
  - **Silent Client-Side Math**: `fetchLiveAgencyBookings()` fabricates `commissionBDT = total_amount * 0.07` and `markupBDT = total_amount * 0.04` on the client instead of reading server-computed integer paisa ledger fields.

### 2.3 `apps/web-hotel` (React/Vite Hotel PMS)
- **Portal State**: Locked behind `HotelAuthContext.tsx` (`isAuthenticated: false`) and `HotelLoginView.tsx`.
- **Existing Client Wiring**: `pmsService.ts` defines `hotelApiClient` and `fetchLiveRoomMatrix`, `fetchLiveHousekeeping`, `fetchLiveAnalytics`.
- **Contract & Auth Gaps**:
  - **Auth**: `hotelApiClient.getToken` reads `localStorage` instead of Supabase session; `HotelAuthContext` is not wired to `GET /api/v1/auth/me`.
  - **Mock-Backed Core**: `getRooms()`, `updateRoomStatus()`, `getReservations()`, `checkIn()`, `checkOut()`, `getHousekeepingTasks()`, `getStaff()`, `getRatePlans()` in `HotelPMSService` operate purely on in-memory `INITIAL_*` arrays from `mockData.ts`.
  - **Bypassed Client & Unauthenticated Backend**: `fetchLiveIcalFeeds`, `fetchLiveAiPricingRules`, `fetchLiveDynamicPricingRecommendations`, `fetchLiveHolidayEvents` use raw `fetch()` without `Authorization` headers, hitting `channel_manager.py` routes that lack `Depends(get_current_user)` and hotel membership validation.
  - **Missing/Unwired Contracts**: Room assignment persistence, staff directory/assignment endpoints, hotel payout/settlement endpoints.

### 2.4 `apps/web-admin` (React/Vite Admin Control Center)
- **Portal State**: Locked behind `AuthContext.tsx` (`user: null`, `hasPermission: () => false`).
- **Existing Client Wiring**: `adminService.ts` defines `adminApiClient` and `fetchLivePayoutBatches`, `approveLivePayoutBatch`, `fetchLivePendingProviders`.
- **Contract & Auth Gaps**:
  - **Contract Mismatch (Verified Bug)**: `packages/api-client/src/client.ts:471` types `getPayoutBatches` as `StandardResponse<PayoutBatchResponse[]>`, whereas `backend/app/api/v1/endpoints/admin_payouts.py:60` returns `PaginatedResponse<PayoutBatchResponse>` (`{ items, total, page, page_size, total_pages }`). Calling `res.data` in `adminService.ts:531` yields `undefined`.
  - **Auth**: `adminApiClient.getToken` reads `localStorage` instead of Supabase session; `AuthContext` is not wired to `GET /api/v1/auth/me`.
  - **Mock-Backed Store**: `AdminDataStore` serves `INITIAL_PLATFORM_METRICS`, `INITIAL_AGENCIES`, `INITIAL_KYC_QUEUE`, `INITIAL_HOTELS`, `INITIAL_TRANSACTIONS`, `INITIAL_REFUNDS`, `INITIAL_ADMIN_USERS`, `INITIAL_AUDIT_LOGS` from memory.
  - **Missing Backend Endpoints**: Admin platform GMV/metrics overview, tenant directory (agencies & hotels list/suspend), refund queue & approval endpoints, server-persisted admin audit log query endpoint, subscription plan admin UI wiring (`/api/v1/admin/plans`).

---

## 3. Recommended Single Source of Truth Pipeline

1. **Backend (`Cline`)**: Define all request/response DTOs in `backend/app/schemas/*.py` using Pydantic v2 (`int` paisa/cents for all monetary fields, `PaginatedResponse[T]` for all list endpoints, `StandardResponse[T]` for single-resource/action endpoints).
2. **OpenAPI Export (`Cline` / `Blackbox`)**: Run `pnpm run export:openapi` to update `docs/openapi.json` whenever backend routes/schemas change.
3. **Client & Validation Sync (`Copilot`)**: Generate or update `packages/api-client/src/types.ts` & `client.ts` and `packages/validation/src/*.ts` directly from `docs/openapi.json` (prefer `openapi-typescript` in CI to fail builds on schema drift).
4. **Portal Consumption (`Kilo Code` / `Copilot`)**: All portals consume `@shopnojatra/api-client` with Supabase session token injection and `@shopnojatra/design-system` error/loading/empty states.
