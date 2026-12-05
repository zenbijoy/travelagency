# ShopnoJatra — Dependency-Aware Engineering Roadmap

**Document Owner**: Antigravity (CTO & Principal Enterprise Architect)  
**Principle**: Do NOT start all modules simultaneously. Advance strictly in dependency and risk-mitigation order.

---

## Phase 0: Hygiene, Secret Quarantine & Uncommitted Work Reconciliation (IMMEDIATE)
- **Objective**: Eliminate residual secret exposure, secure uncommitted backend endpoints, and establish a clean baseline on `integration/approved-baseline`.
- **Dependencies**: None.
- **Ownership & Agents**:
  - `Antigravity`: Root `.env.local` & `.env.example` audit; coordinate commit/worktree split.
  - `Cline`: `backend/app/core/config.py`, `backend/app/core/security.py`, `backend/app/api/v1/endpoints/channel_manager.py`, `transit.py`, `flight_gds.py`.
- **Deliverables**:
  1. Remove `DATABASE_URL` from root `.env.local`; remove `TICKET_SIGNING_PRIVATE_KEY` placeholder from root `.env.example`.
  2. Add hardcoded `TICKET_SIGNING_PRIVATE_KEY` default to `insecure_secrets` in `backend/app/core/config.py` (or remove default).
  3. Fix `backend/app/core/security.py:78-84` so RS256 without JWKS fails closed (`AuthenticationError`) instead of falling back to `SUPABASE_JWT_SECRET`.
  4. Add `Depends(get_current_user)` + hotel/tenant membership checks to all 22 routes in `channel_manager.py` (except intentionally public iCal token feed if token-authenticated) and auth checks to `transit.py` / `flight_gds.py` admin/write routes.
  5. Document credential rotation steps for any previously exposed `DATABASE_URL` / `TICKET_SIGNING_PRIVATE_KEY` (do NOT rotate live prod secrets without explicit authorization).
- **Acceptance Criteria**: Zero secrets in root `.env*`; `channel_manager.py` rejects unauthenticated requests with 401 and cross-hotel requests with 403; `security.py` fails closed on missing JWKS.
- **Required Tests**: New pytest cases in `test_auth_rbac.py` and `test_channel_manager_and_pricing.py`; `test_production_webhook_secrets.py`.
- **Estimated Complexity**: Low–Medium.
- **Blocking Issues**: Uncommitted changes across 50+ files in working tree must be cleanly staged/committed by subsystem owner.

---

## Phase 1: Zero-Trust Portal Authentication & API Contract Alignment
- **Objective**: Replace localStorage token stubs and hard-locked auth contexts in `web-agency`, `web-hotel`, and `web-admin` with real Supabase Auth + `GET /api/v1/auth/me` verification, and fix `@shopnojatra/api-client` contract mismatches.
- **Dependencies**: Phase 0.
- **Ownership & Agents**:
  - `Copilot`: `packages/api-client/`, `packages/validation/`.
  - `Kilo Code`: `apps/web-agency/`, `apps/web-hotel/`, `apps/web-admin/`.
  - `Cline`: `backend/app/api/v1/endpoints/auth.py` (if `/auth/me` needs membership list for multi-tenant portals).
- **Deliverables**:
  1. Fix `ShopnoJatraClient.admin.getPayoutBatches` return type (`PaginatedResponse<PayoutBatchResponse>`).
  2. Add typed `channelManager` methods to `packages/api-client/src/client.ts` (eliminating raw `fetch()` in `pmsService.ts`).
  3. Wire Supabase Auth (`@supabase/supabase-js`) + `GET /api/v1/auth/me` in `web-admin/src/context/AuthContext.tsx`, `web-hotel/src/context/HotelAuthContext.tsx`, and `web-agency/src/context/AgencyContext.tsx`.
  4. Remove `DEMO_TENANTS` / `usr-1` default state from `AgencyContext.tsx`.
- **Acceptance Criteria**: Valid Supabase user with `admin_users` row can sign into `web-admin`; non-admin receives 403; `web-hotel` resolves `hotel_id` from `/auth/me`; `web-agency` resolves `agency_id` and `tenants` from `/auth/me`.
- **Required Tests**: `@shopnojatra/api-client` unit tests; Playwright/Vitest auth-gate tests for all 3 portals.
- **Estimated Complexity**: Medium.

---

## Phase 2: Secure Quote-Redemption Checkout & Financial Integrity
- **Objective**: Unblock `apps/web-public` checkout safely with server-generated, time-bounded quotes, integer-paisa pricing, and idempotent payment initiation.
- **Dependencies**: Phase 1.
- **Ownership & Agents**:
  - `Cline`: `backend/app/schemas/booking.py`, `backend/app/api/v1/endpoints/bookings.py`, `payments.py`, `booking_service.py`, `payment_service.py`.
  - `Copilot`: `packages/api-client/`, `apps/web-public/src/lib/api.ts`, `apps/web-public/src/components/BookingModal.tsx`.
  - `Blackbox`: Concurrency, double-booking, and price-tampering E2E tests.
- **Deliverables**:
  1. Server-persisted `booking_quotes` table/service with expiry, inventory reference, server-calculated integer-paisa `total_paisa`, taxes, and fees.
  2. Update `POST /api/v1/bookings` to require `quote_id` (rejecting/ignoring any client-supplied `unit_price`), validate quote ownership & expiry atomically inside `SELECT ... FOR UPDATE`.
  3. Update `POST /api/v1/payments/initiate` to read persisted `booking.total_amount` server-side.
  4. Wire `apps/web-public` `submitBooking()` to quote → booking → payment initiation flow.
- **Acceptance Criteria**: Client-tampered prices are impossible; expired quotes return 410/400; duplicate `X-Idempotency-Key` returns idempotent replay; `BookingModal` completes end-to-end checkout in staging.
- **Required Tests**: Pytest price-tampering, expired-quote, idempotency, and double-booking concurrency tests; `web-public` Playwright checkout spec.
- **Estimated Complexity**: High.

---

## Phase 3: Remove Mock Services & Complete B2B/Admin Persistence
- **Objective**: Eliminate all in-memory mock data stores (`mockData.ts`, `AdminDataStore`, `HotelPMSService` local arrays, `generateBookings()`) and implement missing backend CRUD endpoints.
- **Dependencies**: Phase 1.
- **Ownership & Agents**:
  - `Cline`: Missing backend endpoints for Admin (GMV metrics, tenant directory, refund approval, audit log query), Agency (CRM customers, team invites, payout request), and Hotel PMS (staff directory/assignment).
  - `Copilot`: Add corresponding typed methods to `packages/api-client`.
  - `Kilo Code`: Replace all mock methods in `web-agency`, `web-hotel`, `web-admin` with `@shopnojatra/api-client` calls, pagination, loading skeletons, and error states.
- **Acceptance Criteria**: Zero `mockData.ts` imports in production builds; all mutations persist across page reloads in PostgreSQL.
- **Required Tests**: Backend RBAC + tenant isolation tests for every new endpoint; frontend integration tests.
- **Estimated Complexity**: High.

---

## Phase 4: SaaS Monetization & Entitlements (Subscriptions, Metering, Billing)
- **Objective**: Build out the remaining SaaS layers on top of the completed Phase 5.1 Subscription Plan Engine (`subscription_plans`, `plan_versions`).
- **Dependencies**: Phase 2 & Phase 3.
- **Ownership & Agents**:
  - `Cline`: `tenant_subscriptions` state machine (`TRIALING`, `ACTIVE`, `PAST_DUE`, `SUSPENDED`, `CANCELLED`, `EXPIRED`), `EntitlementService` (plan features + tenant overrides + Redis cache), `UsageMeteringService`, `InvoiceService`, Celery renewal/trial-expiry/overdue tasks.
  - `Kilo Code`: Subscription & billing UI in `web-agency`, `web-hotel`, and `web-admin`.
- **Acceptance Criteria**: Plan limits enforced server-side on API calls; invoices generated in integer paisa/cents; webhook-driven subscription renewals idempotent.
- **Required Tests**: State machine transition tests, entitlement enforcement tests, Celery beat task tests.
- **Estimated Complexity**: High.

---

## Phase 5: Observability, CI/CD, Backup/DR & Performance Scaling
- **Objective**: Productionize SRE, CI/CD, and disaster recovery controls.
- **Dependencies**: Phase 2 & Phase 3.
- **Ownership & Agents**:
  - `Copilot`: Update `.github/workflows/ci.yml` to run `pnpm --filter @shopnojatra/* typecheck/build/test`, Playwright with Chromium, OpenAPI drift check, and `gitleaks` secret scan.
  - `Cline`: OpenTelemetry tracing, Prometheus RED metrics, structured JSON logging, Celery dead-letter/retry policies, PgBouncer & DB backup/PITR verification.
  - `Blackbox`: Full E2E regression, load testing (Locust/k6), security penetration checklist.
- **Acceptance Criteria**: All CI gates green on PRs; PITR restore tested in staging; p95 latency & error-rate dashboards live.
- **Estimated Complexity**: Medium–High.
