# ShopnoJatra — Portal Authentication, API Client Contract & Hotel PMS Integration Report (P1)

**Status**: `INTEGRATED & TYPECHECKED`  
**Owners**: Kilo Code (`web-agency`, `web-hotel`, `web-admin`), Copilot (`packages/api-client`), Cline (`GET /api/v1/auth/me`)  
**Audit Date**: 2026-12-01  

---

## 1. Backend `/api/v1/auth/me` Contract Alignment (`Cline`)

Updated `backend/app/schemas/user.py` (`CurrentUser`, `UserTenantMembershipSummary`) and `backend/app/api/deps.py` (`get_current_user`):
- Serializes `is_active_admin` (`@computed_field`) and `effective_permissions` (`@computed_field`, resolved from `admin_users.role` + per-user `admin_permissions` overrides).
- Resolves and serializes `full_name`, `agency_id`, `agency_name`, `agency_role`, `hotel_id`, `hotel_name`, `hotel_role`, `tenant_memberships`, and `active_tenant_id` strictly from PostgreSQL (`admin_users`, `agencies`, `agency_team_members`, `hotels`, `hotel_staff`, `tenant_memberships`, `tenants`, `user_profiles`).
- Verified in `backend/tests/test_auth_rbac.py` (**5 passed, 0 failed**), including profile-role privilege-escalation rejection.

---

## 2. `@shopnojatra/api-client` Contract Fixes (`Copilot`)

Updated `packages/api-client/src/types.ts` and `packages/api-client/src/client.ts`:
- **Fixed `admin.getPayoutBatches`**: Changed return type from `StandardResponse<PayoutBatchResponse[]>` to `PaginatedResponse<PayoutBatchResponse>` matching `backend/app/api/v1/endpoints/admin_payouts.py:60`; updated `PayoutBatchResponse` fields (`total_paisa`, `total_bdt`, `payout_count`, `created_by`, `paid_at`, `payouts`) and fixed `apps/web-admin/src/services/adminService.ts` to consume the paginated response.
- **Fixed `admin.createPayoutBatch`**: Aligned to `minimum_threshold_paisa` query parameter matching `admin_payouts.py:110`.
- **Fixed `auth.me()`**: Aligned return type to `StandardResponse<CurrentUserResponse>`.
- **Fixed `hotelPms` return types**: `getMatrix`, `createUnit`, `updateUnit`, `checkIn`, `getHousekeeping`, `transitionHousekeeping`, and `getAnalytics` aligned to unwrapped backend DTOs matching `backend/app/api/v1/endpoints/hotel_pms.py`.
- **Added typed `channelManager` namespace**: Added all typed methods for channel sync overview, OTA channels, mappings, conflict checks, double-booking locks, simulation, AI pricing rules/recommendations/apply, holidays, and iCal feeds.

---

## 3. Portal Authentication Bootstrap (`Kilo Code`)

All three portals now share a unified session bootstrap (`src/lib/authClient.ts`):
- Stores session tokens in `window.sessionStorage` (no `localStorage` stubs, no demo users, no `usr-1`, no `DEMO_TENANTS`).
- Checks JWT `exp` expiration (`isJwtExpired`), supports Supabase refresh-token rotation (`grant_type=refresh_token`), fires remote logout (`POST /auth/v1/logout`) on sign-out, and emits session-expired events on `401` or expired tokens.
- Validates every session server-side via `GET /api/v1/auth/me`:
  - **`apps/web-admin`** (`AuthContext.tsx`, `adminService.ts`): Enforces `me.is_active_admin === true`, resolves `permissions` exclusively from `me.effective_permissions`, disables client-side `switchRole`/`loginAs`.
  - **`apps/web-hotel`** (`HotelAuthContext.tsx`, `Header.tsx`, `main.tsx`): Enforces server-resolved `me.hotel_id`, displays verified property name & staff identity, adds working `Sign Out` button, prevents client-controlled `hotelId`.
  - **`apps/web-agency`** (`AgencyContext.tsx`, `AgencyLayout.tsx`, `Header.tsx`, `main.tsx`, `agencyApi.ts`): Removed `DEMO_TENANTS` & `usr-1` initialization; resolves `tenants`, `currentTenant`, `activeTenantId`, and `activeRole` strictly from `/api/v1/auth/me`, passes `X-Tenant-Id` only for verified memberships, restores authenticated workspace inside `AgencyLayout` with logout, and removed silent `getTenantBookings('agency-green-holidays')` fallback.

---

## 4. Hotel PMS & Channel Manager Integration (`apps/web-hotel/src/services/pmsService.ts`)

- Removed all 12 raw unauthenticated `fetch()` calls and hardcoded `00000000-0000-0000-0000-000000000001` hotel IDs.
- Wired `hotelApiClient.channelManager.*` and `hotelApiClient.hotelPms.*` using the authenticated session and `hotelId` from `useHotelAuth()`.
- Removed fake successful mutations (`toggleChannelAutoSync`, `triggerManualSync`, `simulateBooking`, `toggleAiPricingRule`, `addAiPricingRule`, `applyDynamicPricing` now execute real backend requests and surface real errors).
- Handles `401` (triggers session expiration) and `403` (surfaces property access error) cleanly; `ChannelManagerDashboard` and `AiDynamicPricingSuite` display honest unavailable banners when backend calls fail.
- Typechecks (`pnpm --filter @shopnojatra/api-client typecheck`, `web-admin`, `web-agency`, `web-hotel`) all exited `0`.
