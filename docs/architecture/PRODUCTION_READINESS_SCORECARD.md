# ShopnoJatra — Production Readiness Scorecard

**Document Owner**: Antigravity (CTO & Principal Enterprise Architect)  
**Assessment Date**: 2026-12-01  
**Overall Verdict**: **NO-GO (NOT PRODUCTION READY)** — Critical P0/P1 security, auth, contract, and persistence blockers remain open.

---

## 1. Gate Summary

| Gate | Domain | Rating | Primary Verified Evidence / Blocking Findings |
|---|---|---|---|
| **Gate A** | **Security** | **FAIL** | 1. `backend/app/api/v1/endpoints/channel_manager.py` (22 routes) lacks `get_current_user` and hotel/tenant ownership checks.<br>2. Root `.env.local` still contains `DATABASE_URL`; `.env.example` lists `TICKET_SIGNING_PRIVATE_KEY`.<br>3. `backend/app/core/config.py` has hardcoded fallback `TICKET_SIGNING_PRIVATE_KEY` not listed in `insecure_secrets`.<br>4. `backend/app/core/security.py:78-84` RS256 branch falls back to `SUPABASE_JWT_SECRET` when JWKS is unavailable instead of failing closed.<br>5. *Positive*: `test_tenant_isolation.py`, `test_auth_rbac.py`, `test_production_webhook_secrets.py` (18/18 passed); `web-admin` and `web-hotel` default sessions removed and hard-locked. |
| **Gate B** | **Data Integrity** | **CONDITIONAL PASS** | 1. *Positive*: `BookingService` uses `SELECT ... FOR UPDATE` + idempotency; `LedgerService` uses integer paisa double-entry; `SubscriptionPlanService` uses integer cents + immutable `plan_versions`.<br>2. *Fail/Gap*: `POST /api/v1/bookings` (`backend/app/schemas/booking.py:37`) still accepts client-supplied `unit_price: float` instead of redeeming a server-signed quote. |
| **Gate C** | **Integration** | **FAIL** | 1. `web-agency`, `web-hotel`, and `web-admin` are hard-locked behind auth walls because Supabase Auth + `GET /api/v1/auth/me` is not wired.<br>2. `agencyApi.ts`, `pmsService.ts`, and `adminService.ts` retain full in-memory mock data stores (`DEMO_TENANTS`, `INITIAL_*`).<br>3. `pmsService.ts:806-841` uses raw unauthenticated `fetch()` bypassing `@shopnojatra/api-client`.<br>4. `@shopnojatra/api-client` `getPayoutBatches` expects `StandardResponse<PayoutBatchResponse[]>` while backend returns `PaginatedResponse<PayoutBatchResponse>`.<br>5. `web-public` `submitBooking()` throws `501` (checkout disabled). |
| **Gate D** | **Reliability** | **CONDITIONAL PASS** | 1. *Positive*: 6 Celery task modules with Beat schedules; core security pytest suites (18/18) passed.<br>2. *Not Verified / Gap*: Full pytest suite + new uncommitted tests not run together in this pass; Playwright Chromium missing locally so web E2E journeys unverified; `.github/workflows/ci.yml` does not yet build/test `apps/web-*` or `packages/api-client` (`ci.yml` still references legacy root/AGEN/hotel npm scripts). |
| **Gate E** | **Business Readiness** | **FAIL** | 1. Public checkout is blocked (501).<br>2. B2B Agency, Hotel PMS, and Admin web portals are locked/offline.<br>3. SaaS Subscription Plan Engine (`subscriptions.py`) is implemented on backend, but tenant subscription lifecycle, entitlement engine, usage metering, and invoicing are not yet built. |

---

## 2. Prioritized Risk Register (Source-Verified)

| ID | Severity | Location | Finding | Required Action |
|---|---|---|---|---|
| **RISK-01** | **P0** | `backend/app/api/v1/endpoints/channel_manager.py` | 22 endpoints exposed without `Depends(get_current_user)` or hotel membership verification. | Add `get_current_user` + hotel/tenant authorization guard to all routes. |
| **RISK-02** | **P0** | `.env.local`, `backend/app/core/config.py` | `DATABASE_URL` present in root `.env.local`; hardcoded `TICKET_SIGNING_PRIVATE_KEY` fallback in `config.py` omitted from `insecure_secrets`. | Remove `DATABASE_URL` from `.env.local`; blocklist/remove hardcoded key default in `config.py`; rotate exposed dev/staging credentials. |
| **RISK-03** | **P0** | `backend/app/schemas/booking.py`, `apps/web-public/src/lib/api.ts` | `POST /api/v1/bookings` accepts client-supplied `unit_price: float`; public checkout throws `501`. | Implement server-generated quote creation & atomic quote-redemption contract. |
| **RISK-04** | **P1** | `backend/app/core/security.py:78-84` | RS256 JWT branch falls back to `SUPABASE_JWT_SECRET` when JWKS fetch returns `None`. | Fail closed (`AuthenticationError`) when RS256 JWKS cannot be retrieved. |
| **RISK-05** | **P1** | `apps/web-{admin,hotel,agency}/src/context/` | Portals are hard-locked or use `DEMO_TENANTS` because Supabase Auth + `/api/v1/auth/me` is not wired. | Integrate Supabase Auth session + `/api/v1/auth/me` server-resolved RBAC/tenants. |
| **RISK-06** | **P1** | `packages/api-client/src/client.ts:471`, `apps/web-hotel/src/services/pmsService.ts` | `getPayoutBatches` response type mismatch (`StandardResponse` vs `PaginatedResponse`); `pmsService.ts` uses raw `fetch()` and mock arrays. | Align `@shopnojatra/api-client` with `docs/openapi.json`; remove raw `fetch()` and mock fallbacks. |
| **RISK-07** | **P1** | `apps/web-{agency,hotel,admin}` + `backend/` | Missing backend endpoints for Admin GMV/tenants/audit/refunds, Agency CRM/team/payout-request, Hotel staff. | Implement backend endpoints with RBAC/tenant tests, then wire portals. |
